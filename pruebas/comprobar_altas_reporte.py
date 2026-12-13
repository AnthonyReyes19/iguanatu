"""Prueba el corte real de noviembre de 2026 en un SQLite temporal."""
import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch


def comprobar(archivo):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    contenido = archivo.read_bytes()
    with TemporaryDirectory() as directorio:
        os.environ["DATABASE_URL"] = f"sqlite:///{(Path(directorio) / 'prueba.sqlite').as_posix()}"
        os.environ["SECRET_KEY"] = "clave-de-la-prueba-local-sin-acceso-externo"
        os.environ["IGUANATU_EMAIL_MODE"] = "disabled"

        import invitaciones
        import main
        import models
        from fastapi.testclient import TestClient
        from lector_reporte_consumo import leer_resumen
        from modelos_fidelizacion import AcreditacionPeriodo, ConsumoPeriodo, LoteConsumo, PerfilFidelizacion
        from preparar_fidelizacion import preparar_tablas
        from security import get_password_hash

        _, ventas = leer_resumen(contenido)
        por_fila = {venta.fila: venta for venta in ventas}
        estacio = por_fila[4].documento[1]
        cedula_sin_correo = por_fila[8].documento[1]
        ruc = por_fila[81].documento[1]
        cedula_del_ruc = por_fila[1588].documento[1]
        clave = "Prueba-local#2026"
        preparar_tablas(main.engine)
        try:
            with main.SessionLocal() as db:
                hash_local = get_password_hash(clave)
                db.add_all([
                    models.Usuario(username="admin_prueba", rol="admin", hashed_password=hash_local),
                    models.Usuario(username=estacio, rol="cliente", hashed_password=hash_local),
                    models.Cliente(cedula=estacio, nombres="Cliente de control", apellidos="", puntos_acumulados=1),
                    models.Parametro(puntos_por_dolar=1),
                ])
                db.commit()

            with TestClient(main.app) as api, patch.object(invitaciones, "enviar_invitacion") as correo:
                def login(usuario, password=clave):
                    return api.post("/auth/login", json={"username": usuario, "password": password})

                admin = login("admin_prueba")
                assert admin.status_code == 200
                headers = {"Authorization": "Bearer " + admin.json()["access_token"]}

                def cargar(endpoint, **extras):
                    return api.post(
                        f"/admin/consumo-periodo/{endpoint}", headers=headers,
                        data={"desde": "2026-11-01", "hasta": "2026-11-30", **extras},
                        files={"archivo": (archivo.name, contenido)},
                    )

                vista = cargar("vista-previa")
                assert vista.status_code == 200
                filas = {f["fila"]: f for f in vista.json()["filas"]}
                assert filas[4]["alta"] is None
                assert filas[8]["alta"] and not filas[8]["alta"]["permite_invitacion"]
                assert filas[81]["alta"]["fila_cedula"] == 1588
                assert filas[81]["alta"]["permite_invitacion"]
                assert filas[1588]["total"] == "0.00" and filas[1588]["alta"] is None
                assert filas[1588]["estado"] == "sin_consumo"
                assert all(f["alta"] is None for f in filas.values() if f["estado"] == "consumidor_final")

                def confirmar(altas=()):
                    return cargar("confirmar", huella=vista.json()["huella"], aceptar_regla="true",
                                  altas=json.dumps(altas))

                primero = confirmar()
                assert primero.status_code == 200
                assert primero.json()["puntos_acreditados"] == 138
                lote = primero.json()["lote_id"]
                assert confirmar().json()["puntos_acreditados"] == 0

                altas = [
                    {"fila": 8, "huella": filas[8]["alta"]["huella"]},
                    {"fila": 81, "huella": filas[81]["alta"]["huella"], "invitar": True},
                ]
                assert confirmar([altas[0], {"fila": 1588, "huella": "0" * 64}]).status_code == 409
                assert confirmar([dict(altas[1], huella="0" * 64)]).status_code == 409
                with main.SessionLocal() as db:
                    assert db.query(models.Cliente).count() == 1
                correo.assert_not_called()

                with ThreadPoolExecutor(max_workers=2) as pool:
                    respuestas = list(pool.map(confirmar, [altas, altas]))
                assert all(r.status_code == 200 for r in respuestas)
                resultados = [r.json() for r in respuestas]
                assert all(r["lote_id"] == lote for r in resultados)
                assert sorted(r["puntos_acreditados"] for r in resultados) == [0, 101]
                assert sum(r["perfiles_creados"] for r in resultados) == 2
                assert sum(r["ruc_vinculados"] for r in resultados) == 1
                assert sum(r["invitaciones_programadas"] for r in resultados) == 1
                correo.assert_called_once()
                assert confirmar().json()["puntos_acreditados"] == 0

                with main.SessionLocal() as db:
                    clientes = {c.cedula: c for c in db.query(models.Cliente)}
                    assert clientes[estacio].puntos_acumulados == 139
                    assert clientes[cedula_del_ruc].puntos_acumulados == 13
                    assert clientes[cedula_sin_correo].puntos_acumulados == 88
                    assert clientes[cedula_sin_correo].correo is None
                    assert not clientes[cedula_del_ruc].correo_verificado
                    assert db.query(LoteConsumo).count() == 1
                    assert db.query(ConsumoPeriodo).count() == db.query(AcreditacionPeriodo).count() == 3
                    assert db.query(PerfilFidelizacion).filter_by(ruc=ruc).one().cliente_id == clientes[cedula_del_ruc].id

                assert login(cedula_del_ruc).status_code == 401
                assert login(cedula_sin_correo).status_code == 401
                token = correo.call_args.args[3]
                assert api.post("/auth/activar", json={"token": token, "password": clave}).status_code == 200
                sesion = login(cedula_del_ruc)
                assert sesion.status_code == 200
                perfil = api.get("/clientes/me/consumos-periodo", headers={
                    "Authorization": "Bearer " + sesion.json()["access_token"],
                })
                assert perfil.json()["registros"][0]["monto"] == "13.79"
        finally:
            main.engine.dispose()
    print("Alta desde el reporte, RUC, repetición y activación comprobados. No se envió correo.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archivo", type=Path, help="Ruta al Excel real del corte de noviembre de 2026")
    comprobar(parser.parse_args().archivo)
