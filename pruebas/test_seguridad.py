"""Pruebas aisladas de permisos; usa SQLite temporal, nunca MySQL real.

En el backend instalado con todas sus dependencias pueden ejecutarse con:
    pytest -q pruebas/test_seguridad.py
Ejecutar desde la raíz del repositorio IguanaTu.
"""
import importlib
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

ROOT = Path(__file__).resolve().parents[1] / "backend"


@pytest.fixture
def contexto(tmp_path, monkeypatch):
    # NUNCA enviar correos reales durante pytest, aunque el usuario tenga Brevo SMTP activo.
    monkeypatch.setenv("IGUANATU_EMAIL_MODE", "disabled")
    # Sustituimos solo el almacenamiento y el hash de contraseñas para
    # comprobar las rutas con un MySQL inexistente y una SQLite aislada.
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test_iguanatu.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    fake_db = types.ModuleType("database")
    fake_db.engine = engine
    fake_db.Base = declarative_base()
    fake_db.SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    fake_security = types.ModuleType("security")
    fake_security.SECRET_KEY = "test-only-key-do-not-use-in-real-project"
    fake_security.ALGORITHM = "HS256"
    fake_security.get_password_hash = lambda password: "hash:" + password
    fake_security.verify_password = lambda password, hashed: hashed == "hash:" + password

    def token(data):
        payload = {**data, "exp": datetime.now(timezone.utc) + timedelta(hours=2)}
        return jwt.encode(payload, fake_security.SECRET_KEY, algorithm="HS256")

    fake_security.create_access_token = token

    monkeypatch.syspath_prepend(str(ROOT))
    monkeypatch.setitem(sys.modules, "database", fake_db)
    monkeypatch.setitem(sys.modules, "security", fake_security)
    # Las clases deben basarse en la Base de nuestra SQLite aislada.
    for name in ("main", "models", "schemas"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    modelos = importlib.import_module("models")
    main = importlib.import_module("main")
    with fake_db.SessionLocal() as db:
        db.add_all([
            modelos.Usuario(username="admin_prueba", rol="admin", hashed_password="hash:password123"),
            modelos.Usuario(username="0912345678", rol="cliente", hashed_password="hash:password123"),
            modelos.Usuario(username="0999999999", rol="cliente", hashed_password="hash:password123"),
            modelos.Cliente(nombres="Ana", apellidos="Ejemplo", cedula="0912345678", telefono="0991001001", puntos_acumulados=0),
            modelos.Cliente(nombres="Beto", apellidos="Ejemplo", cedula="0999999999", telefono="0991001002", puntos_acumulados=0),
        ])
        db.commit()
    with TestClient(main.app) as cliente:
        yield cliente, fake_db, modelos, fake_security
    engine.dispose()
    for name in ("main", "models", "schemas"):
        sys.modules.pop(name, None)


def auth_headers(cliente, username):
    r = cliente.post("/auth/login", json={"username": username, "password": "password123"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def test_login_admin_y_cliente(contexto):
    cli, _, _, _ = contexto
    administrador = auth_headers(cli, "admin_prueba")
    cliente = auth_headers(cli, "0912345678")
    assert cli.get("/auth/me", headers=administrador).json()["rol"] == "admin"
    assert cli.get("/auth/me", headers=cliente).json()["rol"] == "cliente"
    assert cli.get("/auth/me").status_code == 401


def test_cliente_no_accede_a_admin(contexto):
    cli, _, _, _ = contexto
    cliente = auth_headers(cli, "0912345678")
    assert cli.get("/clientes", headers=cliente).status_code == 403
    assert cli.get("/compras-historial", headers=cliente).status_code == 403
    assert cli.get("/analisis-riesgo", headers=cliente).status_code == 403
    assert cli.post("/clientes", headers=cliente, json={
        "cedula": "0900123456", "nombres": "Otro", "apellidos": "Usuario", "telefono": "0900000000",
    }).status_code == 403
    assert cli.post("/compras", headers=cliente, json={
        "cliente_id": 1, "monto_total": 10.0, "detalle": "1 Hamburguesa",
    }).status_code == 403


def test_cliente_solo_ve_su_perfil(contexto):
    cli, _, _, _ = contexto
    uno = cli.get("/clientes/me", headers=auth_headers(cli, "0912345678"))
    dos = cli.get("/clientes/me", headers=auth_headers(cli, "0999999999"))
    assert uno.status_code == dos.status_code == 200
    assert uno.json()["cedula"] == "0912345678"
    assert dos.json()["cedula"] == "0999999999"
    assert cli.get("/clientes/me").status_code == 401
    assert cli.get("/clientes/me", headers=auth_headers(cli, "admin_prueba")).status_code == 403


def test_registro_manual_descontinuado(contexto):
    cli, dbmod, modelos, _ = contexto
    cuenta = {"username": "0922222222", "password": "clave_segura_0123"}
    assert cli.post("/auth/registro", json=cuenta).status_code == 401
    assert cli.post("/auth/registro", json=cuenta, headers=auth_headers(cli,"0912345678")).status_code == 403
    assert cli.post("/auth/registro", json=cuenta, headers=auth_headers(cli,"admin_prueba")).status_code == 410


def test_compra_nueva_autorizada_y_trazable(contexto):
    cli, dbmod, modelos, _ = contexto
    administrador = auth_headers(cli, "admin_prueba")
    with dbmod.SessionLocal() as db:
        id_cliente = db.query(modelos.Cliente).filter_by(cedula="0912345678").one().id
    r = cli.post("/compras", headers=administrador, json={
        "cliente_id": id_cliente, "monto_total": 8.75, "detalle": "1 Hamburguesa de la Casa",
    })
    assert r.status_code == 200, r.text
    assert r.json()["puntos_ganados"] == 8
    hist = cli.get("/compras-historial", headers=administrador)
    assert hist.status_code == 200
    assert hist.json()["registros"][0]["puntos_ganados"] == 8
    with dbmod.SessionLocal() as db:
        compra = db.query(modelos.Compra).one()
        mp = db.query(modelos.MovimientoPunto).one()
        assert mp.compra_id == compra.id
        assert db.query(modelos.Cliente).filter_by(id=id_cliente).one().puntos_acumulados == 8


def test_token_falsificado_y_sin_token(contexto):
    cli, _, _, fake = contexto
    assert cli.get("/clientes").status_code == 401
    assert cli.get("/clientes", headers={"Authorization": "Bearer algo_inventado"}).status_code == 401
    token_falso = fake.create_access_token({"sub": "0912345678", "rol": "admin"})
    assert cli.get("/clientes", headers={"Authorization": "Bearer " + token_falso}).status_code == 401


def test_token_expirado_y_rol_revocado(contexto):
    cli, dbmod, modelos, fake = contexto
    caducado = jwt.encode({
        "sub": "admin_prueba", "rol": "admin",
        "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
    }, fake.SECRET_KEY, algorithm="HS256")
    assert cli.get("/clientes", headers={"Authorization": "Bearer " + caducado}).status_code == 401
    token_valido = auth_headers(cli, "admin_prueba")
    with dbmod.SessionLocal() as db:
        db.query(modelos.Usuario).filter_by(username="admin_prueba").update({"rol": "cliente"})
        db.commit()
    assert cli.get("/clientes", headers=token_valido).status_code == 401

# --------------------------------------------------------
# Mejora 04: promociones, canjes y cupones.
# --------------------------------------------------------
def test_promociones_solo_admin_y_validaciones(contexto):
    cli, _, _, _ = contexto
    administrador = auth_headers(cli, 'admin_prueba')
    cliente = auth_headers(cli, '0912345678')
    datos = {'nombre': 'Hamburguesa gratis', 'descripcion': 'Canje de hamburguesa', 'costo_puntos': 40}
    assert cli.get('/promociones').status_code == 401
    assert cli.get('/promociones', headers=cliente).status_code == 403
    assert cli.post('/promociones', headers=cliente, json=datos).status_code == 403
    assert cli.post('/promociones', headers=administrador, json={**datos, 'costo_puntos': -1}).status_code == 422
    r = cli.post('/promociones', headers=administrador, json=datos)
    assert r.status_code == 201, r.text
    pid = r.json()['id']
    assert cli.get('/promociones', headers=administrador).json()[0]['nombre'] == 'Hamburguesa gratis'
    assert cli.patch(f'/promociones/{pid}/estado', headers=administrador, json={'activa': False}).status_code == 200
    assert cli.patch(f'/promociones/{pid}/estado', headers=administrador, json={'activa': True}).status_code == 200


def test_canje_correcto_y_cupon_sin_doble_descuento(contexto):
    cli, dbmod, modelos, _ = contexto
    admin = auth_headers(cli, 'admin_prueba')
    p = cli.post('/promociones', headers=admin, json={
        'nombre': 'Combo promocional', 'descripcion': 'Combo de prueba', 'costo_puntos': 30
    }).json()['id']
    with dbmod.SessionLocal() as db:
        client = db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        cliente_id = client.id
    r = cli.post('/compras', headers=admin, json={
        'cliente_id': cliente_id, 'detalle': '1 Combo', 'monto_total': 100.0
    })
    assert r.status_code == 200
    canje = cli.post('/canjes', headers=admin, json={
        'cliente_id': cliente_id, 'promocion_id': p,
    })
    assert canje.status_code == 201, canje.text
    assert canje.json()['saldo_anterior'] == 100
    assert canje.json()['saldo_actual'] == 70
    cup_id = canje.json()['cupon_id']
    with dbmod.SessionLocal() as db:
        movimientos = db.query(modelos.MovimientoPunto).order_by(modelos.MovimientoPunto.id).all()
        assert len(movimientos) == 2
        assert [m.tipo for m in movimientos] == ['acumulacion', 'canje']
        assert movimientos[0].compra_id is not None
        assert movimientos[1].compra_id is None
        assert movimientos[1].cantidad == 30
        cupon = db.query(modelos.Cupon).one()
        assert cupon.estado == 'disponible'
        assert db.query(modelos.Cliente).filter_by(id=cliente_id).one().puntos_acumulados == 70
    assert cli.get('/cupones', headers=admin).json()[0]['id'] == cup_id
    assert cli.post(f'/cupones/{cup_id}/usar', headers=admin).status_code == 200
    assert cli.post(f'/cupones/{cup_id}/usar', headers=admin).status_code == 409
    with dbmod.SessionLocal() as db:
        assert db.query(modelos.Cliente).filter_by(id=cliente_id).one().puntos_acumulados == 70


def test_canje_insuficiente_inactivo_no_muta_saldo(contexto):
    cli, dbmod, modelos, _ = contexto
    admin = auth_headers(cli, 'admin_prueba')
    with dbmod.SessionLocal() as db:
        cliente_id = db.query(modelos.Cliente).filter_by(cedula='0912345678').one().id
    pid = cli.post('/promociones', headers=admin, json={
        'nombre': 'Bebida gratis', 'descripcion': 'Una bebida pequeña', 'costo_puntos': 60,
    }).json()['id']
    canje = {'cliente_id': cliente_id, 'promocion_id': pid}
    assert cli.post('/canjes', headers=admin, json=canje).status_code == 409
    cli.patch(f'/promociones/{pid}/estado', headers=admin, json={'activa': False})
    assert cli.post('/canjes', headers=admin, json=canje).status_code == 409
    with dbmod.SessionLocal() as db:
        assert db.query(modelos.Cliente).filter_by(id=cliente_id).one().puntos_acumulados == 0
        assert db.query(modelos.Cupon).count() == 0
        assert db.query(modelos.MovimientoPunto).count() == 0


def test_cliente_no_puede_canjear_ni_usar_cupones(contexto):
    cli, _, _, _ = contexto
    cliente = auth_headers(cli, '0912345678')
    assert cli.post('/canjes', headers=cliente, json={'cliente_id': 1, 'promocion_id': 1}).status_code == 403
    assert cli.get('/cupones', headers=cliente).status_code == 403
    assert cli.post('/cupones/1/usar', headers=cliente).status_code == 403

# --- Mejora 05: PWA de cliente y aislamiento de datos ---
def test_pwa_no_permite_acceso_sin_token_ni_admin(contexto):
    cli, _, _, _ = contexto
    admin = auth_headers(cli, "admin_prueba")
    endpoints = ["/clientes/me/compras", "/clientes/me/movimientos",
                 "/clientes/me/promociones", "/clientes/me/cupones"]
    for ruta in endpoints:
        assert cli.get(ruta).status_code == 401
        assert cli.get(ruta, headers=admin).status_code == 403


def test_pwa_compras_paginadas_propias_y_puntos_exactos(contexto):
    cli, dbf, modelos, _ = contexto
    admin = auth_headers(cli, "admin_prueba")
    ana = auth_headers(cli, "0912345678")
    beto = auth_headers(cli, "0999999999")
    with dbf.SessionLocal() as db:
        a = db.query(modelos.Cliente).filter_by(cedula="0912345678").one()
        b = db.query(modelos.Cliente).filter_by(cedula="0999999999").one()
        aid, bid = a.id, b.id
    # Compra normal para ambos; el cliente solo recibe sus propias compras.
    a1 = cli.post("/compras", headers=admin, json={"cliente_id": aid, "monto_total": 5.30, "detalle": "1 Hamburguesa"})
    a2 = cli.post("/compras", headers=admin, json={"cliente_id": aid, "monto_total": 8.20, "detalle": "1 Combo"})
    b1 = cli.post("/compras", headers=admin, json={"cliente_id": bid, "monto_total": 70.00, "detalle": "Pedido de Beto"})
    assert a1.status_code == a2.status_code == b1.status_code == 200
    result = cli.get("/clientes/me/compras?limite=1&pagina=1&cliente_id=" + str(bid), headers=ana)
    assert result.status_code == 200
    body = result.json()
    assert body["total"] == 2 and body["total_paginas"] == 2
    assert body["registros"][0]["puntos_ganados"] == 8
    assert "Beto" not in str(body)
    pagina2 = cli.get("/clientes/me/compras?limite=1&pagina=2", headers=ana).json()
    assert pagina2["registros"][0]["puntos_ganados"] == 5
    assert cli.get("/clientes/me/compras", headers=beto).json()["total"] == 1
    assert cli.get("/clientes/me/compras?limite=999", headers=ana).status_code == 422


def test_pwa_movimientos_aislados_y_compras_historicas(contexto):
    cli, dbf, modelos, _ = contexto
    ana = auth_headers(cli, "0912345678")
    beto = auth_headers(cli, "0999999999")
    with dbf.SessionLocal() as db:
        a = db.query(modelos.Cliente).filter_by(cedula="0912345678").one()
        b = db.query(modelos.Cliente).filter_by(cedula="0999999999").one()
        db.add_all([
            modelos.Compra(cliente_id=a.id, detalle="Compra antigua", monto_total=14),
            modelos.MovimientoPunto(cliente_id=a.id, cantidad=14, tipo="acumulacion"),
            modelos.MovimientoPunto(cliente_id=b.id, cantidad=9, tipo="acumulacion"),
        ])
        db.commit()
    compras = cli.get("/clientes/me/compras", headers=ana).json()
    assert compras["registros"][0]["puntos_ganados"] is None
    movimientos = cli.get("/clientes/me/movimientos", headers=ana).json()
    assert movimientos["total"] == 1
    assert movimientos["registros"][0]["variacion"] == 14
    assert cli.get("/clientes/me/movimientos", headers=beto).json()["total"] == 1


def test_pwa_promociones_cupones_aislados_y_estados(contexto):
    cli, dbf, modelos, _ = contexto
    admin = auth_headers(cli, "admin_prueba")
    ana = auth_headers(cli, "0912345678")
    beto = auth_headers(cli, "0999999999")
    with dbf.SessionLocal() as db:
        a = db.query(modelos.Cliente).filter_by(cedula="0912345678").one()
        b = db.query(modelos.Cliente).filter_by(cedula="0999999999").one()
        a.puntos_acumulados = 30
        b.puntos_acumulados = 5
        aid, bid = a.id, b.id
        db.commit()
    promo = cli.post("/promociones", headers=admin, json={"nombre":"Limonada", "descripcion":"Una limonada de prueba", "costo_puntos":10})
    assert promo.status_code == 201
    promo_id = promo.json()["id"]
    lista_a = cli.get("/clientes/me/promociones", headers=ana).json()
    lista_b = cli.get("/clientes/me/promociones", headers=beto).json()
    assert lista_a[0]["puede_canjear"] is True
    assert lista_b[0]["puede_canjear"] is False
    canje = cli.post("/canjes", headers=admin, json={"cliente_id":aid, "promocion_id":promo_id})
    assert canje.status_code == 201
    cupon_id = canje.json()["cupon_id"]
    cupones_a = cli.get("/clientes/me/cupones?cliente_id=" + str(bid), headers=ana).json()
    cupones_b = cli.get("/clientes/me/cupones", headers=beto).json()
    assert len(cupones_a) == 1 and cupones_a[0]["estado"] == "disponible"
    assert cupones_b == []
    assert cli.post(f"/cupones/{cupon_id}/usar", headers=admin).status_code == 200
    assert cli.get("/clientes/me/cupones", headers=ana).json()[0]["estado"] == "canjeado"
    movimientos = cli.get("/clientes/me/movimientos", headers=ana).json()["registros"]
    assert movimientos[0]["variacion"] == -10
    assert movimientos[0]["compra_id"] is None
    assert cli.patch(f"/promociones/{promo_id}/estado", headers=admin, json={"activa":False}).status_code == 200
    assert cli.get("/clientes/me/promociones", headers=ana).json() == []

# --------------------------------------------------------
# Pruebas agregadas: contrasenas y puntos historicos
# --------------------------------------------------------
def test_cliente_cambia_contrasena_e_invalida_token_anterior(contexto):
    cli, _, _, _ = contexto
    token_viejo = auth_headers(cli, '0912345678')
    r = cli.put('/auth/cambiar-password', headers=token_viejo, json={
        'password_actual': 'password123', 'password_nueva': 'nueva-clave-fuerte-987'
    })
    assert r.status_code == 200, r.text
    assert cli.get('/clientes/me', headers=token_viejo).status_code == 401
    assert cli.post('/auth/login', json={'username':'0912345678','password':'password123'}).status_code == 401
    nuevo = cli.post('/auth/login', json={'username':'0912345678','password':'nueva-clave-fuerte-987'})
    assert nuevo.status_code == 200
    assert cli.get('/clientes/me', headers={'Authorization':f"Bearer {nuevo.json()['access_token']}"}).status_code == 200


def test_cambio_clave_rechaza_actual_incorrecta_y_clave_corta(contexto):
    cli, dbmod, modelos, _ = contexto
    cab = auth_headers(cli, '0912345678')
    assert cli.put('/auth/cambiar-password', headers=cab, json={
        'password_actual': 'equivocada', 'password_nueva': 'nueva-segura-1234'
    }).status_code == 400
    assert cli.put('/auth/cambiar-password', headers=cab, json={
        'password_actual': 'password123', 'password_nueva': '123'
    }).status_code == 422
    assert cli.put('/auth/cambiar-password', headers=cab, json={
        'password_actual': 'password123', 'password_nueva': 'password123'
    }).status_code == 422  # contraseña muy común: la validación central la rechaza antes
    with dbmod.SessionLocal() as db:
        assert db.query(modelos.Usuario).filter_by(username='0912345678').one().hashed_password == 'hash:password123'


def test_recuperacion_admin_y_aislamiento_de_cliente(contexto, monkeypatch):
    cli, dbmod, modelos, _ = contexto
    import main
    enviados=[]
    monkeypatch.setattr(main.invitaciones, 'enviar_restablecimiento',
                        lambda correo,nombre,cedula,token: enviados.append(token) or True)
    admin = auth_headers(cli, 'admin_prueba')
    cab = auth_headers(cli, '0912345678')
    ruta = '/admin/clientes/0912345678/enviar-recuperacion'
    assert cli.post(ruta).status_code == 401
    assert cli.post(ruta, headers=cab).status_code == 403
    assert cli.post(ruta, headers=admin).status_code == 409
    with dbmod.SessionLocal() as db:
        perfil = db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        perfil.correo='ana@iguanatu-pruebas.ec'
        perfil.correo_verificado=True
        db.commit()
    assert cli.post(ruta, headers=admin).status_code == 200
    assert len(enviados)==1
    assert cli.post('/auth/confirmar-recuperacion', json={'token': enviados[0], 'password': 'clave-nueva-2026'}).status_code == 200
    assert cli.get('/clientes/me', headers=cab).status_code == 401
    assert cli.post('/auth/login', json={'username':'0912345678', 'password':'clave-nueva-2026'}).status_code == 200
    assert cli.post('/auth/confirmar-recuperacion', json={'token': enviados[0], 'password': 'otraClave2026!'}).status_code == 400


def test_estimacion_historica_no_modifica_saldo(contexto):
    cli, dbmod, modelos, _ = contexto
    with dbmod.SessionLocal() as db:
        cliente = db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        db.add(modelos.Compra(cliente_id=cliente.id, monto_total=14.75, detalle='Compra sintetica'))
        db.commit()
    cab = auth_headers(cli, '0912345678')
    compras = cli.get('/clientes/me/compras', headers=cab).json()['registros']
    assert compras[0]['puntos_ganados'] is None
    assert compras[0]['puntos_simulados'] == 14
    assert compras[0]['origen_puntos'] == 'estimacion_sintetica'
    assert cli.get('/clientes/me', headers=cab).json()['puntos_acumulados'] == 0


def test_reconciliador_unico_descarta_ambiguos(contexto):
    from importlib.util import spec_from_file_location, module_from_spec
    spec = spec_from_file_location('reconciliador', Path(__file__).resolve().parents[1] / 'scripts' / 'reconciliar_compras_antiguas.py')
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    from types import SimpleNamespace as O
    fecha = datetime(2026, 1, 5, 11, 30, 0)
    c1 = O(id=11, cliente_id=1, fecha=fecha, monto_total=25.50)
    c2 = O(id=12, cliente_id=1, fecha=fecha, monto_total=25.10)
    c3 = O(id=13, cliente_id=2, fecha=fecha, monto_total=9.99)
    m1 = O(id=21, cliente_id=1, fecha=fecha, tipo='acumulacion', cantidad=25, compra_id=None)
    m2 = O(id=22, cliente_id=2, fecha=fecha, tipo='acumulacion', cantidad=9, compra_id=None)
    m3 = O(id=23, cliente_id=1, fecha=fecha, tipo='canje', cantidad=25, compra_id=None)
    pares, ambiguos = mod.buscar_pares([c1,c2,c3],[m1,m2,m3])
    assert [(m.id,c.id) for m,c in pares] == [(22,13)]
    assert len(ambiguos)==1
    assert m1.compra_id is None and m3.compra_id is None

# --------------------------------------------------------
# Mejora 06: cuentas PWA automáticas e invitaciones seguras.
# --------------------------------------------------------
def test_alta_cliente_crea_cuenta_inactiva_y_activa_por_enlace(contexto, monkeypatch):
    monkeypatch.setenv('IGUANATU_EMAIL_MODE', 'smtp')
    cli, dbmod, modelos, _ = contexto
    import main
    enviados = []
    monkeypatch.setattr(main.invitaciones, 'enviar_invitacion',
                        lambda correo, nombre, cedula, token: enviados.append((correo, cedula, token)) or True)
    admin = auth_headers(cli, 'admin_prueba')
    alta = cli.post('/clientes', headers=admin, json={
        'nombres': 'Sara', 'apellidos': 'Demo', 'cedula': '0911111110',
        'telefono': '0991122334', 'correo': 'sara@example.test'
    })
    assert alta.status_code == 201, alta.text
    assert alta.json()['correo_enviado'] is True
    assert alta.json()['estado_pwa'] == 'pendiente_activacion'
    assert len(enviados) == 1
    with dbmod.SessionLocal() as db:
        cuenta = db.query(modelos.Usuario).filter_by(username='0911111110').one()
        perfil = db.query(modelos.Cliente).filter_by(cedula='0911111110').one()
        assert perfil.correo == 'sara@example.test'
        assert cuenta.activo is False
        assert cuenta.token_activacion_hash != enviados[0][2]
    assert cli.post('/auth/login', json={'username': '0911111110', 'password': '0911111110'}).status_code == 401
    token = enviados[0][2]
    debil = cli.post('/auth/activar', json={'token': token, 'password': '0911111110'})
    assert debil.status_code == 422
    activo = cli.post('/auth/activar', json={'token': token, 'password': 'NuevaClave2026!'} )
    assert activo.status_code == 200, activo.text
    assert cli.post('/auth/activar', json={'token': token, 'password': 'otraClave2026!'}).status_code == 400
    assert cli.post('/auth/login', json={'username': '0911111110', 'password': 'NuevaClave2026!'}).status_code == 200


def test_alta_sin_correo_verifica_nuevo_antes_de_activar(contexto, monkeypatch):
    monkeypatch.setenv('IGUANATU_EMAIL_MODE', 'smtp')
    cli, dbmod, modelos, _ = contexto
    import main
    tokens=[]; verificaciones=[]
    monkeypatch.setattr(main.invitaciones, 'enviar_invitacion',
                        lambda correo,nombre,cedula,token: tokens.append(token) or True)
    monkeypatch.setattr(main.invitaciones, 'enviar_verificacion_correo',
                        lambda correo,nombre,token: verificaciones.append(token) or True)
    admin=auth_headers(cli, 'admin_prueba')
    alta=cli.post('/clientes', headers=admin, json={'nombres':'Pedro', 'apellidos':'Demo',
        'cedula':'0922222229', 'telefono':'0991122000'})
    assert alta.status_code==201 and not alta.json()['correo_enviado']
    assert cli.post('/admin/clientes/0922222229/invitacion', headers=admin).status_code==400
    r=cli.put('/admin/clientes/0922222229/correo', headers=admin, json={'correo':'pedro@iguanatu-pruebas.ec','password_admin':'password123','identidad_verificada':True,'motivo':'sin_correo'})
    assert r.status_code==200, r.text
    with dbmod.SessionLocal() as db:
        assert db.query(modelos.Cliente).filter_by(cedula='0922222229').one().correo is None
    assert cli.post('/admin/clientes/0922222229/invitacion', headers=admin).status_code==400
    confirmado=cli.post('/auth/verificar-correo', json={'token':verificaciones[0]})
    assert confirmado.status_code==200, confirmado.text
    assert len(tokens)==1
    assert cli.post('/auth/activar', json={'token':tokens[0],'password':'Secreta2026!'}).status_code==200
    assert cli.post('/admin/clientes/0922222229/invitacion', headers=admin).status_code==409


def test_invitaciones_requieren_administrador(contexto):
    cli, _, _, _ = contexto
    cab = auth_headers(cli, '0912345678')
    assert cli.post('/admin/clientes/0912345678/invitacion').status_code == 401
    assert cli.post('/admin/clientes/0912345678/invitacion', headers=cab).status_code == 403
    assert cli.put('/admin/clientes/0912345678/correo', json={'correo': 'x@example.test'}, headers=cab).status_code == 403
    assert cli.post('/auth/activar', json={'token': 'token_falso_con_largo_suficiente', 'password': 'Clave1234!'}).status_code == 400


def test_alta_no_acepta_cuenta_arbitraria_ni_puntos_desde_el_frontend(contexto):
    cli, _, _, _ = contexto
    admin = auth_headers(cli, 'admin_prueba')
    datos = {'nombres': 'Test', 'apellidos': 'Test', 'cedula': '0933333333', 'telefono': '0991112222'}
    assert cli.post('/clientes', headers=admin, json={**datos, 'puntos_acumulados': 1000}).status_code == 422
    assert cli.post('/clientes', headers=admin, json={**datos, 'correo': 'no_es_correo'}).status_code == 422
    assert cli.post('/clientes', headers=admin, json={**datos, 'cedula': '123'}).status_code == 422


# --------------------------------------------------------
# Mejora 06 definitiva: archivo reversible, recuperación y correos.
# --------------------------------------------------------
def test_archivar_y_restaurar_conserva_compras_y_revoca_sesion(contexto):
    cli, dbmod, modelos, _ = contexto
    admin = auth_headers(cli, 'admin_prueba')
    cab = auth_headers(cli, '0912345678')
    compra=cli.post('/compras',headers=admin,json={'cliente_id':1,'monto_total':8.5,'detalle':'Prueba'})
    assert compra.status_code==200
    assert cli.delete('/admin/clientes/0912345678').status_code==401
    assert cli.delete('/admin/clientes/0912345678',headers=cab).status_code==403
    resp=cli.delete('/admin/clientes/0912345678',headers=admin)
    assert resp.status_code==200,resp.text
    assert all(c['cedula']!='0912345678' for c in cli.get('/clientes',headers=admin).json())
    assert cli.get('/clientes/me',headers=cab).status_code==401
    assert cli.post('/auth/login',json={'username':'0912345678','password':'password123'}).status_code==401
    assert cli.post('/compras',headers=admin,json={'cliente_id':1,'monto_total':8.5,'detalle':'Nueva compra'}).status_code==404
    assert cli.get('/compras-historial',headers=admin).json()['total']==1
    assert any(c['cedula']=='0912345678' for c in cli.get('/admin/clientes/archivados',headers=admin).json())
    assert cli.post('/admin/clientes/0912345678/restaurar',headers=admin).status_code==200
    assert any(c['cedula']=='0912345678' for c in cli.get('/clientes',headers=admin).json())
    # Restaurar el perfil NO reactiva automáticamente las credenciales previas.
    assert cli.post('/auth/login',json={'username':'0912345678','password':'password123'}).status_code==401
    with dbmod.SessionLocal() as db:
        perfil=db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        assert perfil.puntos_acumulados==8


def test_correo_cambia_solo_tras_confirmacion(contexto, monkeypatch):
    cli, dbmod, modelos, _ = contexto
    import main
    verificaciones=[]
    monkeypatch.setattr(main.invitaciones,'enviar_verificacion_correo',
                        lambda correo,nombre,token: verificaciones.append(token) or True)
    monkeypatch.setattr(main.invitaciones,'notificar_cambio_correo', lambda *_: True)
    admin=auth_headers(cli,'admin_prueba')
    r=cli.put('/admin/clientes/0912345678/correo',headers=admin,json={'correo':'ana@iguanatu-pruebas.ec','password_admin':'password123','identidad_verificada':True,'motivo':'correo_erroneo'})
    assert r.status_code==200,r.text
    with dbmod.SessionLocal() as db:
        perfil=db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        assert perfil.correo is None and perfil.correo_pendiente=='ana@iguanatu-pruebas.ec'
    assert cli.post('/auth/verificar-correo',json={'token':verificaciones[0]}).status_code==200
    assert cli.post('/auth/verificar-correo',json={'token':verificaciones[0]}).status_code==400
    with dbmod.SessionLocal() as db:
        perfil=db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        assert perfil.correo=='ana@iguanatu-pruebas.ec' and perfil.correo_verificado


def test_olvidar_password_respuesta_neutra_y_uso_unico(contexto, monkeypatch):
    cli, dbmod, modelos, _=contexto
    import main
    enviados=[]
    monkeypatch.setattr(main.invitaciones,'enviar_restablecimiento', lambda correo,nombre,cedula,token: enviados.append(token) or True)
    assert cli.post('/auth/solicitar-recuperacion',json={'cedula':'0998887777'}).status_code==200
    assert not enviados
    with dbmod.SessionLocal() as db:
        perfil=db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        perfil.correo='ana@iguanatu-pruebas.ec';perfil.correo_verificado=True
        db.commit()
    resp=cli.post('/auth/solicitar-recuperacion',json={'cedula':'0912345678'})
    assert resp.status_code==200 and len(enviados)==1
    assert cli.post('/auth/confirmar-recuperacion',json={'token':enviados[0],'password':'ClaveNueva2026!'}).status_code==200
    assert cli.post('/auth/confirmar-recuperacion',json={'token':enviados[0],'password':'ClaveDos2026!'}).status_code==400
    assert cli.post('/auth/login',json={'username':'0912345678','password':'ClaveNueva2026!'}).status_code==200


def test_rechazo_correo_sintetico_y_duplicado(contexto):
    cli,dbmod,modelos,_=contexto
    admin=auth_headers(cli,'admin_prueba')
    r=cli.put('/admin/clientes/0912345678/correo',headers=admin,json={'correo':'falso@example.invalid','password_admin':'password123','identidad_verificada':True,'motivo':'correo_erroneo'})
    assert r.status_code==422
    with dbmod.SessionLocal() as db:
        perfil=db.query(modelos.Cliente).filter_by(cedula='0999999999').one()
        perfil.correo='usado@iguanatu-pruebas.ec'
        db.commit()
    r=cli.put('/admin/clientes/0912345678/correo',headers=admin,json={'correo':'usado@iguanatu-pruebas.ec','password_admin':'password123','identidad_verificada':True,'motivo':'correo_erroneo'})
    assert r.status_code==409


# Mejora 06.1: validaciones consistentes, correo propio y recuperación por email.
def test_contrasenas_minimo_ocho_maximo_sesenta_cuatro_y_comunes(contexto):
    cli, _, _, _ = contexto
    import schemas
    import pydantic
    for valor in ('1234567', 'x'*65, '12345678', 'password123', 'aaaaaaaa'):
        with pytest.raises(pydantic.ValidationError):
            schemas.ConfirmarRecuperacion(token='x'*28, password=valor)
    for valor in ('Ab7!xy9Z', '94627185', 'Clave-con-espacios 26!', 'z'*63+'!'):
        assert schemas.ConfirmarRecuperacion(token='x'*28, password=valor).password == valor
    assert cli.put('/auth/cambiar-password', headers=auth_headers(cli,'0912345678'), json={
        'password_actual':'password123','password_nueva':'Ab7!xy9Z'
    }).status_code == 200


def test_cedula_diez_digitos_todos_los_formularios(contexto):
    cli, _, _, _ = contexto
    admin = auth_headers(cli, 'admin_prueba')
    for c in ('123456789','12345678901','abcd123456','12345a6789'):
        r=cli.post('/clientes', headers=admin, json={'cedula':c,'nombres':'Prueba','apellidos':'Cedula','telefono':'0992222222'})
        assert r.status_code == 422, (c,r.text)
    assert cli.post('/clientes', headers=admin, json={'cedula':'0900123456','nombres':'Prueba','apellidos':'Cedula','telefono':'0992222222'}).status_code == 201


def test_login_por_correo_solo_verificado_y_mismo_perfil(contexto):
    cli, dbmod, modelos, _ = contexto
    with dbmod.SessionLocal() as db:
        per=db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        per.correo='ana-demo@pruebas.ec'; per.correo_verificado=False; db.commit()
    assert cli.post('/auth/login', json={'username':'ana-demo@pruebas.ec','password':'password123'}).status_code == 401
    with dbmod.SessionLocal() as db:
        per=db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        per.correo_verificado=True; db.commit()
    resp=cli.post('/auth/login', json={'username':'ANA-DEMO@PRUEBAS.EC','password':'password123'})
    assert resp.status_code == 200
    cab={'Authorization':'Bearer '+resp.json()['access_token']}
    assert cli.get('/clientes/me', headers=cab).json()['cedula']=='0912345678'


def test_recuperacion_por_correo_no_cambia_clave_hasta_confirmar(contexto,monkeypatch):
    cli, dbmod, modelos, _ = contexto
    import main
    mensajes=[]
    monkeypatch.setattr(main.invitaciones,'enviar_restablecimiento',lambda correo,nombre,cedula,t: mensajes.append(t) or True)
    with dbmod.SessionLocal() as db:
        per=db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        per.correo='ana-demo@pruebas.ec';per.correo_verificado=True;db.commit()
    r=cli.post('/auth/solicitar-recuperacion',json={'identificador':'ANA-DEMO@PRUEBAS.EC'})
    assert r.status_code == 200 and len(mensajes)==1
    assert cli.post('/auth/login',json={'username':'0912345678','password':'password123'}).status_code==200
    # Segundo correo hace que el primer token deje de ser válido; el password no cambia.
    cli.post('/auth/solicitar-recuperacion',json={'cedula':'0912345678'})
    assert len(mensajes)==2
    assert cli.post('/auth/confirmar-recuperacion',json={'token':mensajes[0],'password':'Ab7!xy9Z'}).status_code==400
    assert cli.post('/auth/confirmar-recuperacion',json={'token':mensajes[1],'password':'Ab7!xy9Z'}).status_code==200
    assert cli.post('/auth/login',json={'username':'0912345678','password':'password123'}).status_code==401
    assert cli.post('/auth/login',json={'username':'0912345678','password':'Ab7!xy9Z'}).status_code==200


def test_cambio_correo_desde_mi_cuenta_pide_clave_y_verificacion(contexto,monkeypatch):
    cli, dbmod, modelos, _ = contexto
    import main
    tokens=[]
    monkeypatch.setattr(main.invitaciones,'enviar_verificacion_correo',lambda co,n,t:tokens.append(t) or True)
    monkeypatch.setattr(main.invitaciones,'notificar_cambio_correo',lambda *_: True)
    cab=auth_headers(cli,'0912345678')
    url='/clientes/me/correo'
    assert cli.put(url,headers=cab,json={'correo':'nueva@pruebas.ec','password_actual':'mala'}).status_code==403
    assert cli.put(url,headers=auth_headers(cli,'admin_prueba'),json={'correo':'nueva@pruebas.ec','password_actual':'password123'}).status_code==403
    assert cli.put(url,headers=cab,json={'correo':'nueva@pruebas.ec','password_actual':'password123'}).status_code==200
    with dbmod.SessionLocal() as db:
        per=db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        assert per.correo is None and per.correo_pendiente=='nueva@pruebas.ec'
    assert cli.post('/auth/verificar-correo',json={'token':tokens[0]}).status_code==200
    with dbmod.SessionLocal() as db:
        per=db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        assert per.correo=='nueva@pruebas.ec' and per.correo_verificado and per.correo_pendiente is None


def test_admin_cambio_correo_exige_verificacion_presencial_y_password(contexto,monkeypatch):
    cli, _, _, _ = contexto
    import main
    monkeypatch.setattr(main.invitaciones,'enviar_verificacion_correo',lambda *_:True)
    admin=auth_headers(cli,'admin_prueba')
    url='/admin/clientes/0912345678/correo'
    basico={'correo':'nuevo@pruebas.ec','motivo':'sin_acceso_al_anterior','identidad_verificada':True,'password_admin':'password123'}
    assert cli.put(url,headers=admin,json={**basico,'identidad_verificada':False}).status_code==403
    assert cli.put(url,headers=admin,json={**basico,'password_admin':'incorrecta'}).status_code==403
    assert cli.put(url,headers=auth_headers(cli,'0912345678'),json=basico).status_code==403
    assert cli.put(url,headers=admin,json=basico).status_code==200


def test_activar_rechaza_cedula_y_password_trivial_aun_con_ocho_caracteres(contexto,monkeypatch):
    cli, _, _, _ = contexto
    import main
    invitaciones=[]
    monkeypatch.setattr(main.invitaciones,'enviar_invitacion',lambda co,n,c,t:invitaciones.append(t) or True)
    admin=auth_headers(cli,'admin_prueba')
    r=cli.post('/clientes',headers=admin,json={'cedula':'0900123456','nombres':'Test','apellidos':'Seguro','telefono':'0999999999','correo':'test@pruebas.ec'})
    assert r.status_code==201 and invitaciones
    assert cli.post('/auth/activar',json={'token':invitaciones[0],'password':'12345678'}).status_code==422
    assert cli.post('/auth/activar',json={'token':invitaciones[0],'password':'0900123456'}).status_code==422
    assert cli.post('/auth/activar',json={'token':invitaciones[0],'password':'Ab7!xy9Z'}).status_code==200

# =============================================================
# Mejora 07: CRUD catalogo, carrito, montos calculados y snapshots
# =============================================================

def test_m07_productos_solo_admin_y_alta(contexto):
    cli, _, _, _ = contexto
    administrador = auth_headers(cli, "admin_prueba")
    cliente = auth_headers(cli, "0912345678")
    datos = {"codigo":"HAMB01", "nombre":"Hamburguesa de prueba", "categoria":"Hamburguesas",
             "descripcion":"Prueba academica", "precio":"5.75"}
    assert cli.get('/productos').status_code == 401
    assert cli.get('/productos', headers=cliente).status_code == 403
    assert cli.post('/productos', json=datos, headers=cliente).status_code == 403
    r = cli.post('/productos', json=datos, headers=administrador)
    assert r.status_code == 201, r.text
    assert r.json()['precio'] == '5.75'
    assert cli.post('/productos', json=datos, headers=administrador).status_code == 409
    assert len(cli.get('/productos', headers=administrador).json()) == 1


def test_m07_venta_dos_productos_calcula_total_y_puntos(contexto):
    cli, dbmod, modelos, _ = contexto
    admin = auth_headers(cli,'admin_prueba')
    uno = cli.post('/productos',json={"codigo":"COMBO1","nombre":"Combo prueba","categoria":"Combos",
        "descripcion":"test","precio":"8.25"},headers=admin).json()['id']
    dos = cli.post('/productos',json={"codigo":"BEBIDA1","nombre":"Bebida prueba","categoria":"Bebidas",
        "descripcion":"test","precio":"1.75"},headers=admin).json()['id']
    with dbmod.SessionLocal() as db:
        perfil = db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        cid = perfil.id
        saldo_antes = perfil.puntos_acumulados
    venta = cli.post('/compras-catalogo', headers=admin, json={"cliente_id":cid,"items":[
        {"producto_id":uno,"cantidad":2},{"producto_id":dos,"cantidad":1}]})
    assert venta.status_code == 201, venta.text
    v = venta.json()
    assert v['monto_total'] == 18.25
    assert v['puntos_ganados'] == 18
    assert len(v['items']) == 2
    assert v['items'][0]['subtotal'] == '16.50'
    assert v['items'][1]['subtotal'] == '1.75'
    with dbmod.SessionLocal() as db:
        perfil = db.query(modelos.Cliente).filter_by(id=cid).one()
        assert perfil.puntos_acumulados == saldo_antes + 18
        movimientos = db.query(modelos.MovimientoPunto).filter_by(compra_id=v['id']).all()
        assert len(movimientos) == 1 and movimientos[0].cantidad == 18
        detalles = db.query(modelos.DetalleCompra).filter_by(compra_id=v['id']).all()
        assert len(detalles) == 2
    historial = cli.get('/compras-historial', headers=admin).json()['registros']
    assert any(c['compra_id']==v['id'] and c['puntos_ganados']==18 for c in historial)
    app = cli.get('/clientes/me/compras', headers=auth_headers(cli,'0912345678')).json()['registros']
    assert app[0]['id'] == v['id'] and len(app[0]['items']) == 2
    assert cli.get(f"/compras/{v['id']}/productos", headers=admin).json()['items'][0]['precio_unitario'] == '8.25'


def test_m07_frontend_no_puede_enviar_monto_ni_detalle(contexto):
    cli, dbmod, modelos, _ = contexto
    admin = auth_headers(cli,'admin_prueba')
    pid = cli.post('/productos',json={"codigo":"POS001","nombre":"Producto para total","categoria":"POS",
        "descripcion":"test","precio":"4.50"},headers=admin).json()['id']
    with dbmod.SessionLocal() as db:
        cid = db.query(modelos.Cliente).filter_by(cedula='0912345678').one().id
        antes = db.query(modelos.Compra).count()
    r = cli.post('/compras-catalogo',headers=admin,json={"cliente_id":cid,
        "items":[{"producto_id":pid,"cantidad":2}], "monto_total":0.01})
    assert r.status_code == 422
    r2 = cli.post('/compras-catalogo',headers=admin,json={"cliente_id":cid,
        "items":[{"producto_id":pid,"cantidad":2}]})
    assert r2.status_code == 201 and r2.json()['monto_total']==9.0
    with dbmod.SessionLocal() as db:
        assert db.query(modelos.Compra).count() == antes + 1


def test_m07_errores_validacion_no_mutan_saldo(contexto):
    cli, dbmod, modelos, _ = contexto
    admin = auth_headers(cli,'admin_prueba')
    pid = cli.post('/productos',json={"codigo":"C01","nombre":"Producto activo","categoria":"POS",
        "descripcion":"test","precio":"3.00"},headers=admin).json()['id']
    with dbmod.SessionLocal() as db:
        cid = db.query(modelos.Cliente).filter_by(cedula='0912345678').one().id
        saldo = db.query(modelos.Cliente).filter_by(id=cid).one().puntos_acumulados
        compras_antes = db.query(modelos.Compra).count()
    variantes = [
        {"cliente_id":cid,"items":[]},
        {"cliente_id":cid,"items":[{"producto_id":pid,"cantidad":0}]},
        {"cliente_id":cid,"items":[{"producto_id":pid,"cantidad":1},{"producto_id":pid,"cantidad":1}]},
        {"cliente_id":cid,"items":[{"producto_id":999999,"cantidad":1}]},
    ]
    for datos in variantes:
        r=cli.post('/compras-catalogo',headers=admin,json=datos)
        assert r.status_code in (409,422), (datos,r.text)
    with dbmod.SessionLocal() as db:
        assert db.query(modelos.Cliente).filter_by(id=cid).one().puntos_acumulados == saldo
        assert db.query(modelos.Compra).count() == compras_antes


def test_m07_inactivo_no_se_puede_vender_y_precio_historico_inmutable(contexto):
    cli, dbmod, modelos, _ = contexto
    admin = auth_headers(cli,'admin_prueba')
    pid = cli.post('/productos',json={"codigo":"TESTPR","nombre":"Producto original","categoria":"POS",
        "descripcion":"test","precio":"6.25"},headers=admin).json()['id']
    with dbmod.SessionLocal() as db:
        cid = db.query(modelos.Cliente).filter_by(cedula='0912345678').one().id
    r=cli.post('/compras-catalogo',headers=admin,json={"cliente_id":cid,"items":[{"producto_id":pid,"cantidad":1}]})
    assert r.status_code==201
    id_compra=r.json()['id']
    assert cli.patch(f'/productos/{pid}', headers=admin,json={"precio":"9.50","nombre":"Producto renombrado"}).status_code==200
    snapshot = cli.get(f'/compras/{id_compra}/productos',headers=admin).json()['items'][0]
    assert snapshot['precio_unitario']=='6.25' and snapshot['nombre']=='Producto original'
    assert cli.patch(f'/productos/{pid}',headers=admin,json={"activo":False}).status_code==200
    assert cli.post('/compras-catalogo',headers=admin,json={"cliente_id":cid,"items":[{"producto_id":pid,"cantidad":1}]}).status_code==409
    assert not cli.get('/productos',headers=admin).json()
    assert len(cli.get('/productos?incluir_inactivos=true',headers=admin).json())==1


def test_m07_admin_autorizacion_y_clientes_aislados(contexto):
    cli, dbmod, modelos, _ = contexto
    admin = auth_headers(cli, 'admin_prueba')
    client = auth_headers(cli, '0912345678')
    pid = cli.post('/productos',headers=admin,json={"codigo":"RES001","nombre":"Reservado","categoria":"POS","precio":"2.00"}).json()['id']
    with dbmod.SessionLocal() as db:
        cid = db.query(modelos.Cliente).filter_by(cedula='0912345678').one().id
    datos={"cliente_id":cid,"items":[{"producto_id":pid,"cantidad":1}]}
    assert cli.post('/compras-catalogo',json=datos).status_code == 401
    assert cli.post('/compras-catalogo',headers=client,json=datos).status_code == 403
    assert cli.patch(f'/productos/{pid}',headers=client,json={"precio":"0.01"}).status_code == 403
    assert cli.get('/compras/1/productos',headers=client).status_code == 403
    assert cli.post('/compras-catalogo',headers=admin,json=datos).status_code == 201
    compras_otro=cli.get('/clientes/me/compras',headers=auth_headers(cli,'0999999999')).json()['registros']
    assert not compras_otro


# =============================================================
# Mejora 08: validación Guayas, niveles y promociones por cédula.
# La DB es SQLite temporal. Ningún correo real ni datos del usuario.
# =============================================================

def test_m08_cedula_guayas_modulo10_en_alta(contexto):
    cli, _, _, _ = contexto
    from schemas import cedula_09_valida
    admin = auth_headers(cli, 'admin_prueba')
    assert cedula_09_valida('0900123456')
    for cedula in ('0900123457', '1700123456', '0960123456', '0911111111', '09ab123456'):
        assert not cedula_09_valida(cedula)
        r = cli.post('/clientes', headers=admin, json={
            'cedula': cedula, 'nombres': 'Cliente', 'apellidos': 'Incorrecto',
            'telefono': '0990000000'
        })
        assert r.status_code == 422, (cedula, r.text)
    r = cli.post('/clientes', headers=admin, json={
        'cedula':'0900123456','nombres':'Cliente','apellidos':'Valido','telefono':'0990000000'
    })
    assert r.status_code == 201, r.text


def test_m08_cedulas_historicas_permanecen_operativas(contexto):
    cli, _, _, _ = contexto
    # El fixture histórico es intencionalmente anterior a la validación M08.
    admin = auth_headers(cli, 'admin_prueba')
    assert any(c['cedula'] == '0912345678' for c in cli.get('/clientes', headers=admin).json())
    assert cli.post('/auth/login', json={'username':'0912345678','password':'password123'}).status_code == 200


def test_m08_nivel_depende_de_puntos_ganados_no_saldo(contexto):
    cli, dbmod, modelos, _ = contexto
    admin = auth_headers(cli, 'admin_prueba')
    usuario = auth_headers(cli, '0912345678')
    with dbmod.SessionLocal() as db:
        c = db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        db.add(modelos.MovimientoPunto(cliente_id=c.id, tipo='acumulacion', cantidad=600))
        db.add(modelos.MovimientoPunto(cliente_id=c.id, tipo='canje', cantidad=580))
        c.puntos_acumulados = 20
        db.commit()
    datos = cli.get('/clientes/me', headers=usuario).json()
    assert datos['nivel_fidelizacion'] == 'Oro'
    assert datos['puntos_historicos'] == 600
    assert datos['puntos_acumulados'] == 20
    admin_perfiles = cli.get('/clientes', headers=admin).json()
    assert next(c for c in admin_perfiles if c['cedula']=='0912345678')['nivel_fidelizacion'] == 'Oro'


def test_m08_promos_requieren_nivel_y_saldo_en_backend(contexto):
    cli, dbmod, modelos, _ = contexto
    admin = auth_headers(cli, 'admin_prueba')
    usuario = auth_headers(cli, '0912345678')
    with dbmod.SessionLocal() as db:
        c = db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        c.puntos_acumulados = 80
        db.add(modelos.MovimientoPunto(cliente_id=c.id, tipo='acumulacion', cantidad=200))
        db.commit()
        cid = c.id
    r = cli.post('/promociones', headers=admin,
       json={'nombre':'Cupón Bronce','descripcion':'Para nivel Bronce','costo_puntos':50,'nivel_minimo':'Bronce'})
    assert r.status_code == 201, r.text
    bronce = r.json()['id']
    r = cli.post('/promociones', headers=admin,
       json={'nombre':'Cupón Diamante','descripcion':'Para nivel Diamante','costo_puntos':10,'nivel_minimo':'Diamante'})
    assert r.status_code == 201, r.text
    diamante = r.json()['id']
    assert cli.post('/promociones', headers=admin,
       json={'nombre':'Nivel falso','descripcion':'No permitido','costo_puntos':1,'nivel_minimo':'Legendario'}).status_code == 422
    consulta = cli.get('/promociones/para-cliente/0912345678', headers=admin)
    assert consulta.status_code == 200, consulta.text
    assert consulta.json()['nivel'] == 'Bronce'
    promociones = {p['id']:p for p in consulta.json()['promociones']}
    assert promociones[bronce]['puede_canjear'] is True
    assert promociones[diamante]['puede_canjear'] is False
    assert cli.get('/promociones/para-cliente/0912345678', headers=usuario).status_code == 403
    assert cli.post('/canjes', headers=admin,json={'cliente_id':cid,'promocion_id':diamante}).status_code == 409
    canje = cli.post('/canjes', headers=admin,json={'cliente_id':cid,'promocion_id':bronce})
    assert canje.status_code == 201, canje.text
    assert canje.json()['saldo_actual'] == 30
    assert cli.get('/clientes/me', headers=usuario).json()['nivel_fidelizacion'] == 'Bronce'
    # PWA muestra el nivel correcto, aunque ya no alcanza para otro canje.
    pwa = {p['id']:p for p in cli.get('/clientes/me/promociones',headers=usuario).json()}
    assert pwa[bronce]['cumple_nivel'] is True and pwa[bronce]['puede_canjear'] is False
    assert pwa[diamante]['cumple_nivel'] is False


def test_m08_catalogo_metadatos_sin_cambiar_precio_historial(contexto):
    cli, dbmod, modelos, _ = contexto
    admin = auth_headers(cli, 'admin_prueba')
    r = cli.post('/productos', headers=admin, json={
      'codigo':'M08BEB','nombre':'Bebida de prueba','categoria':'Bebidas',
      'precio':'2.25','tipo_producto':'Bebida', 'presentacion':'500 ml',
      'alergenos':'Ninguno declarado','tiempo_preparacion_min':3
    })
    assert r.status_code == 201, r.text
    producto = r.json(); assert producto['tipo_producto']=='Bebida' and producto['presentacion']=='500 ml'
    r = cli.patch(f"/productos/{producto['id']}", headers=admin, json={
        'presentacion':'750 ml', 'tiempo_preparacion_min': 4,
    })
    assert r.status_code == 200, r.text
    assert r.json()['presentacion'] == '750 ml' and r.json()['precio']=='2.25'
    assert cli.post('/productos', headers=admin, json={
      'codigo':'INV','nombre':'Producto','categoria':'Comidas','precio':'1.25',
      'tiempo_preparacion_min':400}).status_code == 422


def test_m08_consulta_por_cedula_no_modifica_el_saldo(contexto):
    cli, dbmod, modelos, _ = contexto
    admin = auth_headers(cli, 'admin_prueba')
    with dbmod.SessionLocal() as db:
        cliente = db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        saldo = cliente.puntos_acumulados
        n_mov = db.query(modelos.MovimientoPunto).filter_by(cliente_id=cliente.id).count()
    assert cli.get('/promociones/para-cliente/0912345678',headers=admin).status_code == 200
    with dbmod.SessionLocal() as db:
        cliente = db.query(modelos.Cliente).filter_by(cedula='0912345678').one()
        assert cliente.puntos_acumulados == saldo
        assert db.query(modelos.MovimientoPunto).filter_by(cliente_id=cliente.id).count() == n_mov
