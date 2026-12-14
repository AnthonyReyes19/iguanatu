"""Comprueba la activación con alias usando la base temporal de test_seguridad."""
from test_seguridad import auth_headers, contexto


def test_activar_nombre_usuario_e_iniciar_sesion(contexto, monkeypatch):
    api, _, _, _ = contexto
    import main

    invitaciones = {}

    def guardar_invitacion(correo, nombre, cedula, token):
        invitaciones[cedula] = token
        return True

    monkeypatch.setattr(main.invitaciones, "enviar_invitacion", guardar_invitacion)
    admin = auth_headers(api, "admin_prueba")
    primero, segundo = "0911111110", "0922222229"
    clave = "NuevaClave2026!"
    alias = "aliaspruebaiguana"
    for cedula in (primero, segundo):
        alta = api.post("/clientes", headers=admin, json={
            "nombres": "Cliente",
            "apellidos": "Prueba",
            "cedula": cedula,
            "correo": f"cliente{cedula}@example.test",
        })
        assert alta.status_code == 201, alta.text
        assert cedula in invitaciones

    activacion = api.post("/auth/activar", json={
        "token": invitaciones[primero], "password": clave, "nombre_usuario": alias,
    })
    assert activacion.status_code == 200, activacion.text

    repetido = api.post("/auth/activar", json={
        "token": invitaciones[segundo], "password": clave, "nombre_usuario": alias,
    })
    assert repetido.status_code == 409, repetido.text

    for identificador in (alias, primero):
        login = api.post("/auth/login", json={"username": identificador, "password": clave})
        assert login.status_code == 200, login.text
        perfil = api.get("/clientes/me", headers={"Authorization": "Bearer " + login.json()["access_token"]})
        assert perfil.status_code == 200 and perfil.json()["cedula"] == primero

    acceso_incorrecto = api.post("/auth/login", json={"username": alias, "password": "OtraClave2026!"})
    assert acceso_incorrecto.status_code == 401
