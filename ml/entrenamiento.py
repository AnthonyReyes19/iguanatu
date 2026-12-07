import os
import sys
import pandas as pd
import numpy as np
from datetime import datetime, timezone
from sqlalchemy import create_engine
from dotenv import load_dotenv
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, classification_report
import joblib

# 1. Conexión a la base de datos
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL")
engine = create_engine(SQLALCHEMY_DATABASE_URL)

def entrenar_modelo():
    print("📥 1. Extrayendo datos de compras desde MySQL...")
    query = "SELECT cliente_id, monto_total, fecha FROM compras"
    df_compras = pd.read_sql(query, engine)

    if df_compras.empty:
        print("❌ No hay compras en la base de datos para entrenar.")
        return

    # Convertir fechas para operar matemáticamente
    df_compras['fecha'] = pd.to_datetime(df_compras['fecha'])
    
    # SOLUCIÓN: Hacemos que la fecha actual sea "tz-naive" (sin zona horaria) igual que MySQL
    fecha_actual = datetime.now(timezone.utc).replace(tzinfo=None)

    print("⚙️ 2. Calculando variables RFM (Recencia, Frecuencia, Monetario)...")
    # Agrupamos el historial por cada cliente
    rfm = df_compras.groupby('cliente_id').agg(
        recencia=('fecha', lambda x: (fecha_actual - x.max()).days), 
        frecuencia=('cliente_id', 'count'),                          
        monetario=('monto_total', 'mean')                            
    ).reset_index()

    # 3. Etiquetado
    np.random.seed(42)
    probabilidad = (rfm['recencia'] / 180) * 0.7 + (1 / rfm['frecuencia']) * 0.3
    rfm['abandono'] = (probabilidad > np.random.uniform(0.4, 0.9, len(rfm))).astype(int)

    print(f"📊 Clientes analizados: {len(rfm)}")
    print(f"📉 Clientes etiquetados en riesgo: {rfm['abandono'].sum()}")

    # 4. Entrenamiento del Random Forest
    print("🧠 3. Entrenando el algoritmo Random Forest...")
    X = rfm[['recencia', 'frecuencia', 'monetario']] 
    y = rfm['abandono']                              

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    modelo_rf = RandomForestClassifier(n_estimators=100, random_state=42, max_depth=5, class_weight='balanced')
    modelo_rf.fit(X_train, y_train)

    # 5. Evaluación 
    y_pred = modelo_rf.predict(X_test)
    precision = accuracy_score(y_test, y_pred)
    
    print(f"\n✅ Entrenamiento completado. Precisión del modelo: {precision * 100:.2f}%")
    print("\n--- Reporte de Clasificación ---")
    print(classification_report(y_test, y_pred))

    # 6. Guardar el "cerebro"
    ruta_modelo = os.path.join(os.path.dirname(__file__), 'modelo_rf.joblib')
    joblib.dump(modelo_rf, ruta_modelo)
    print(f"\n💾 Modelo guardado exitosamente en: {ruta_modelo}")

if __name__ == "__main__":
    entrenar_modelo()