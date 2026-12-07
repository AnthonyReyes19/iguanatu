"""IguanaTu: evaluación OFFLINE, sin cambios a MySQL o al modelo .joblib.

Ejecutar desde la raíz de IguanaTu con el virtualenv activo:
    python ml/evaluar_modelos_M08.py
Salida: evidencias_ml_m08/evaluacion_modelos.json

AVISO: las etiquetas son SINTÉTICAS (regla RFM), no abandono observado.
Este script entrena dos modelos locales únicamente para compararlos; NO actualiza
el Random Forest cargado por FastAPI ni demuestra retención real.
"""
from pathlib import Path
import json
import os
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, precision_score, recall_score, f1_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')
URL = os.getenv('DATABASE_URL')
if not URL:
    raise SystemExit('Falta DATABASE_URL en .env')
engine = create_engine(URL)
with engine.connect() as conn:  # solo SELECT
    compras = pd.read_sql(text('SELECT cliente_id, monto_total, fecha FROM compras'), conn)
engine.dispose()
if compras.empty:
    raise SystemExit('Sin compras para evaluar')
compras['fecha'] = pd.to_datetime(compras['fecha'])
fecha = datetime.now(timezone.utc).replace(tzinfo=None)
rfm = compras.groupby('cliente_id').agg(
    recencia=('fecha', lambda x: max(0, (fecha-x.max()).days)),
    frecuencia=('cliente_id','count'),
    monetario=('monto_total','mean'),
).reset_index()
# Replica la idea de etiquetado sintético usada en entrenamiento.py, no un churn real.
rng = np.random.RandomState(42)
prob = (rfm['recencia'] / 180) * 0.7 + (1 / rfm['frecuencia']) * 0.3
rfm['abandono_sintetico'] = (prob > rng.uniform(0.4,0.9,len(rfm))).astype(int)
X = rfm[['recencia','frecuencia','monetario']]
y = rfm['abandono_sintetico']
if len(rfm) < 30 or y.nunique() < 2 or y.value_counts().min() < 3:
    raise SystemExit('Datos insuficientes o una sola clase para evaluación reproducible')
X_train,X_test,y_train,y_test = train_test_split(X,y,test_size=.20,random_state=42,stratify=y)
modelos = {
 'Random Forest': RandomForestClassifier(n_estimators=100,max_depth=5,random_state=42,class_weight='balanced'),
 'Regresión logística': make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000,random_state=42)),
}
def evaluar(modelo):
    modelo.fit(X_train,y_train)
    pred = modelo.predict(X_test)
    proba = modelo.predict_proba(X_test)[:,1]
    return {
      'matriz_confusion':confusion_matrix(y_test,pred,labels=[0,1]).tolist(),
      'precision':round(float(precision_score(y_test,pred,zero_division=0)),4),
      'recall':round(float(recall_score(y_test,pred,zero_division=0)),4),
      'f1':round(float(f1_score(y_test,pred,zero_division=0)),4),
      'roc_auc':round(float(roc_auc_score(y_test,proba)),4),
    }
resultado = {
  'fecha_utc':datetime.now(timezone.utc).isoformat(),
  'clientes_analizados':int(len(rfm)),
  'ejemplos_test':int(len(y_test)),
  'positivos_sinteticos':int(y.sum()),
  'semilla':42,
  'advertencia':'Etiquetas generadas desde RFM; validación demostrativa, no clientes perdidos observados. No interpretar métricas como precisión real en producción.',
  'metricas':{nombre:evaluar(modelo) for nombre,modelo in modelos.items()},
}
out=ROOT/'evidencias_ml_m08';out.mkdir(exist_ok=True)
path=out/'evaluacion_modelos.json'
path.write_text(json.dumps(resultado,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(resultado,ensure_ascii=False,indent=2))
print(f'\nGuardado: {path}')
