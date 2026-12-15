"""Prueba integrada de cupones. Crea su propia SQLite temporal."""
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient


def comprobar():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    with TemporaryDirectory() as nombre:
        os.environ["DATABASE_URL"] = f"sqlite:///{(Path(nombre) / 'cupones.sqlite').as_posix()}"
        os.environ["SECRET_KEY"] = "clave-solo-para-probar-cupones-localmente"
        os.environ["IGUANATU_EMAIL_MODE"] = "disabled"
        import beneficios
        import cupones_promocion
        import main
        import models
        from modelos_fidelizacion import CorreccionCumpleanios
        from preparar_fidelizacion import preparar_tablas
        from security import get_password_hash

        preparar_tablas(main.engine)
        nombres = {"admin": "admin_prueba", "titular": "0911111110", "otro": "0922222229", "cumple": "0000000001"}
        clave = "Prueba-cupones#2026"
        with main.SessionLocal.begin() as db:
            clav = get_password_hash(clave)
            for rol, usuario in nombres.items():
                db.add(models.Usuario(username=usuario, rol="admin" if rol == "admin" else "cliente",
                                      hashed_password=clav))
                if rol != "admin":
                    db.add(models.Cliente(cedula=usuario, nombres="Cuenta", apellidos=rol,
                                          puntos_acumulados=0 if rol == "cumple" else 305))
        try:
            with TestClient(main.app) as api:
                def iniciar(usuario):
                    r = api.post("/auth/login", json={"username": usuario, "password": clave})
                    assert r.status_code == 200, r.text
                    return {"Authorization": "Bearer " + r.json()["access_token"]}

                def comprobar_estado(r, codigo):
                    assert r.status_code == codigo, (r.status_code, r.text)
                    return r.json()

                admin, titular, otro, cumpleanero = (iniciar(u) for u in nombres.values())

                def crear(nombre_promo):
                    return comprobar_estado(api.post("/promociones", headers=admin, json={
                        "nombre": nombre_promo, "descripcion": "Promocion de prueba", "costo_puntos": 10,
                    }), 201)["id"]

                limonada, cafe = (crear(n) for n in ("Limonada", "Café mensual"))
                ruta_premios = "/admin/cumpleanios/premios"
                nuevo_premio = {"nombre": "Postre de cumpleaños", "descripcion": "Promocion anual"}
                comprobar_estado(api.post(ruta_premios, headers=titular, json=nuevo_premio), 403)
                premio_creado = comprobar_estado(api.post(ruta_premios, headers=admin, json=nuevo_premio), 201)
                assert premio_creado["costo_puntos"] == 0
                postre = premio_creado["id"]
                catalogo = "/clientes/me/promociones"
                assert postre not in {p["id"] for p in api.get(catalogo, headers=titular).json()}
                assert [p["id"] for p in api.get(ruta_premios, headers=admin).json()] == [postre]
                establecer = "/admin/cumpleanios/configuracion"
                comprobar_estado(api.put(establecer, headers=admin, json={"promocion_id": postre}), 200)
                comprobar_estado(api.put(f"/admin/promociones/{cafe}/frecuencia", headers=admin,
                                          json={"frecuencia": "mensual"}), 200)
                ver = {p["id"]: p for p in comprobar_estado(api.get(catalogo, headers=titular), 200)}
                assert postre not in ver and ver[limonada]["frecuencia"] == "semanal"
                assert ver[cafe]["frecuencia"] == "mensual"

                def emitir(promocion, cliente=titular):
                    return api.post(f"{catalogo}/{promocion}/cupon", headers=cliente)

                comprobar_estado(emitir(postre), 409)
                comprobador = api.get("/clientes/me", headers=titular).json()
                comprobar_estado(api.post("/canjes", headers=admin, json={
                    "cliente_id": comprobador["id"], "promocion_id": postre,
                }), 409)
                assert api.get("/clientes/me", headers=titular).json()["puntos_acumulados"] == 305
                with ThreadPoolExecutor(max_workers=2) as pool:
                    resultados = list(pool.map(emitir, [limonada, limonada]))
                pedidos = [comprobar_estado(r, 200) for r in resultados]
                assert sum(r["emitido"] for r in pedidos) == 1
                assert {r["saldo_actual"] for r in pedidos} == {295}
                codigo = pedidos[0]["codigo"]
                assert codigo.startswith("P") and codigo == pedidos[1]["codigo"]
                assert api.get("/clientes/me/cupones", headers=titular).json()[0]["codigo"] == codigo
                assert api.get("/clientes/me/cupones", headers=otro).json() == []

                def validar(codigo_cupon, usuario=admin, accion="validar"):
                    return api.post(f"/admin/cupones/{accion}", headers=usuario, json={"codigo": codigo_cupon})

                comprobar_estado(validar(codigo, otro), 403)
                identificacion = comprobar_estado(validar(codigo, accion="consultar"), 200)
                assert identificacion["estado"] == "disponible" and identificacion["promocion"] == "Limonada"
                with ThreadPoolExecutor(max_workers=2) as pool:
                    respuestas = list(pool.map(validar, [codigo, codigo]))
                assert sorted(r.status_code for r in respuestas) == [200, 409]
                assert api.get("/clientes/me", headers=titular).json()["puntos_acumulados"] == 295
                assert api.get("/clientes/me/cupones", headers=titular).json()[0]["codigo"] is None
                comprobar_estado(emitir(limonada), 409)
                pedido_mensual = comprobar_estado(emitir(cafe, otro), 200)
                datos_mostrador = {"cliente_id": pedido_mensual["cliente_id"], "promocion_id": cafe}
                mostrador = comprobar_estado(api.post("/canjes", headers=admin, json=datos_mostrador), 201)
                assert mostrador["codigo"] == pedido_mensual["codigo"] and mostrador["saldo_actual"] == 295
                comprobar_estado(validar(pedido_mensual["codigo"]), 200)
                comprobar_estado(api.post("/canjes", headers=admin, json=datos_mostrador), 409)
                comprobar_estado(emitir(cafe, otro), 409)
                limite_mensual = cupones_promocion.periodo(date(2026, 12, 31), "mensual")[2]
                assert limite_mensual == date(2027, 1, 1)
                siguiente_semana = cupones_promocion.periodo(beneficios.hoy_local(), "semanal")[2]
                with patch.object(cupones_promocion, "hoy_local", return_value=siguiente_semana):
                    siguiente = comprobar_estado(emitir(limonada), 200)
                    assert siguiente["codigo"] != codigo and siguiente["saldo_actual"] == 285

                cumple = "/clientes/me/cumpleanios"
                hoy = beneficios.hoy_local()
                manana = hoy + timedelta(days=1)
                comprobar_estado(api.put(cumple, headers=titular, json={"dia": manana.day, "mes": manana.month}), 200)
                assert not api.get(cumple, headers=titular).json()["puede_reclamar"]
                comprobar_estado(api.post(f"{cumple}/cupon", headers=titular), 409)
                ruta_mostrador = f"/admin/clientes/{nombres['titular']}/cumpleanios"
                correccion = {"dia": hoy.day, "mes": hoy.month, "dia_anterior": manana.day,
                              "mes_anterior": manana.month, "motivo": "Datos comprobados en la prueba"}
                comprobar_estado(api.get(ruta_mostrador, headers=titular), 403)
                comprobar_estado(api.put(ruta_mostrador, headers=titular, json=correccion), 403)
                comprobar_estado(api.post(f"{ruta_mostrador}/cupon", headers=titular), 403)
                anterior = comprobar_estado(api.get(ruta_mostrador, headers=admin), 200)
                assert (anterior["mes"], anterior["dia"]) == (manana.month, manana.day)
                comprobar_estado(api.post(f"{ruta_mostrador}/cupon", headers=admin), 409)
                comprobar_estado(api.put(ruta_mostrador, headers=admin, json={**correccion, "mes": 2, "dia": 30}), 422)
                comprobar_estado(api.put(ruta_mostrador, headers=admin, json={**correccion, "dia_anterior": None}), 409)
                actualizado = comprobar_estado(api.put(ruta_mostrador, headers=admin, json=correccion), 200)
                assert actualizado["cambio"] and actualizado["puede_reclamar"]
                assert not comprobar_estado(api.put(ruta_mostrador, headers=admin, json=correccion), 200)["cambio"]
                premio_mostrador = comprobar_estado(api.post(f"{ruta_mostrador}/cupon", headers=admin), 200)
                assert premio_mostrador["costo_puntos"] == 0
                assert api.get(cumple, headers=titular).json()["cupon"]["codigo"] == premio_mostrador["codigo"]
                assert "codigo" not in api.get(ruta_mostrador, headers=admin).json()["cupon"]
                with main.SessionLocal() as db:
                    registro = db.query(CorreccionCumpleanios).one()
                    assert (registro.mes_anterior, registro.dia_anterior) == (manana.month, manana.day)
                    assert (registro.mes, registro.dia, registro.motivo) == (hoy.month, hoy.day, correccion["motivo"])
                assert not api.get(cumple, headers=cumpleanero).json()["puede_reclamar"]
                comprobar_estado(api.put(cumple, headers=cumpleanero, json={"dia": hoy.day, "mes": hoy.month}), 200)
                assert api.get(cumple, headers=cumpleanero).json()["puede_reclamar"]
                premio = comprobar_estado(api.post(f"{cumple}/cupon", headers=cumpleanero), 200)
                assert premio["costo_puntos"] == 0 and len(premio["codigo"]) == 16
                assert api.post(f"{cumple}/cupon", headers=cumpleanero).json()["codigo"] == premio["codigo"]
                assert comprobar_estado(validar(premio["codigo"], accion="consultar"), 200)["tipo"] == "cumpleanios"
                comprobar_estado(validar(premio["codigo"]), 200)
                comprobar_estado(validar(premio["codigo"]), 409)
                ruta_anual = f"/admin/clientes/{nombres['cumple']}/cumpleanios"
                cambio_anual = comprobar_estado(api.put(ruta_anual, headers=admin, json={
                    "dia": manana.day, "mes": manana.month, "dia_anterior": hoy.day,
                    "mes_anterior": hoy.month, "motivo": "Corrección posterior al canje",
                }), 200)
                assert cambio_anual["cambio"] and cambio_anual["cupon"]["estado"] == "canjeado"
                anual = comprobar_estado(api.post(f"{cumple}/cupon", headers=cumpleanero), 200)
                assert anual["estado"] == "canjeado" and anual["codigo"] is None
                assert api.get("/clientes/me", headers=cumpleanero).json()["puntos_acumulados"] == 0
                assert api.get("/clientes/me/movimientos", headers=cumpleanero).json()["total"] == 0
                comprobar_estado(api.put(establecer, headers=admin, json={"promocion_id": None}), 200)
                assert postre not in {p["id"] for p in api.get(catalogo, headers=titular).json()}
                assert api.get("/clientes/me", headers=titular).json()["puntos_acumulados"] == 285
        finally:
            main.engine.dispose()


if __name__ == "__main__":
    comprobar()
    print("Cupones normales y de cumpleaños, cobro único, concurrencia y fechas comprobados.")
