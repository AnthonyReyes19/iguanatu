"""Reconciliacion conservadora de compras de PRUEBA antiguas de IguanaTu.

EJECUTAR CON BACKEND DETENIDO, tras exportar MySQL:
  python scripts/reconciliar_compras_antiguas.py           # SOLO PREVISUALIZA
  python scripts/reconciliar_compras_antiguas.py --apply   # VINCULA UNICOS

No agrega ni retira puntos, no modifica compras, no toca canjes.
Condicion: cliente, segundo exacto, puntos (1 por dolar entero),
y correspondencia UNICA por ambos lados.
"""
import argparse
import csv
import sys
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = (ROOT / "backend") if (ROOT / "backend").is_dir() else (ROOT / "iguanatu" / "backend")
sys.path.insert(0, str(BACKEND))


def _clave_compra(c):
    # Politica historica del dataset sintetico original: 1 punto por dolar entero.
    return (c.cliente_id, c.fecha.replace(microsecond=0), int(Decimal(str(c.monto_total))))


def _clave_movimiento(m):
    return (m.cliente_id, m.fecha.replace(microsecond=0), int(m.cantidad))


def buscar_pares(compras, movimientos):
    grupos_compras = defaultdict(list)
    grupos_movimientos = defaultdict(list)
    for c in compras:
        if c.fecha is not None and c.monto_total is not None and c.monto_total >= 0:
            grupos_compras[_clave_compra(c)].append(c)
    for m in movimientos:
        if m.tipo == "acumulacion" and m.compra_id is None and m.fecha is not None and m.cantidad is not None:
            grupos_movimientos[_clave_movimiento(m)].append(m)
    pares = []
    ambiguos = []
    for clave, grupo in grupos_movimientos.items():
        candidatos = grupos_compras.get(clave, [])
        if len(grupo) == 1 and len(candidatos) == 1:
            pares.append((grupo[0], candidatos[0]))
        elif candidatos:
            ambiguos.append((clave, len(grupo), len(candidatos)))
    return pares, ambiguos


def ejecutar(aplicar=False):
    from database import SessionLocal
    from models import Compra, MovimientoPunto
    db = SessionLocal()
    try:
        # Solo relaciones no asignadas. Nunca se alteran movimientos tipo canje.
        compras = db.query(Compra).filter(~Compra.movimientos.any(MovimientoPunto.tipo == "acumulacion")).all()
        movimientos = db.query(MovimientoPunto).filter(
            MovimientoPunto.tipo == "acumulacion", MovimientoPunto.compra_id.is_(None)
        ).all()
        pares, ambiguos = buscar_pares(compras, movimientos)
        print(f"Compras sin relacion: {len(compras)}")
        print(f"Movimientos de acumulacion sin relacion: {len(movimientos)}")
        print(f"Coincidencias unicas y estrictas: {len(pares)}")
        print(f"Grupos ambiguos: {len(ambiguos)}")
        print(f"Movimientos que seguiran sin vinculo: {len(movimientos)-len(pares)}")
        carpeta = ROOT / "evidencias_reconciliacion"
        carpeta.mkdir(exist_ok=True)
        ruta = carpeta / "pares_preview.csv"
        with ruta.open('w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(['movimiento_id','compra_id','cliente_id','fecha','puntos','monto','metodo'])
            for m,c in pares:
                w.writerow([m.id,c.id,m.cliente_id,m.fecha.isoformat(),m.cantidad,c.monto_total,'unico_cliente_fecha_puntos_simulados'])
        print(f"Reporte de auditoria: {ruta}")
        if not aplicar:
            print("PREVISUALIZACION: no se realizo ninguna modificacion.")
            return
        for mov,comp in pares:
            mov.compra_id = comp.id
        db.commit()
        print(f"APLICADO: {len(pares)} movimientos enlazados; ningun saldo fue modificado.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Confirma escribir solo los pares unicos')
    args = parser.parse_args()
    if args.apply:
        texto = input('¿Exportaste MySQL y detuviste FastAPI? Escribe VINCULAR para continuar: ')
        if texto != 'VINCULAR':
            raise SystemExit('Cancelado. No se han modificado datos.')
    ejecutar(args.apply)
