import os
import hashlib
import secrets
from collections import defaultdict
from threading import Lock
from time import monotonic
from datetime import timedelta
import invitaciones
import cupones_promocion
import joblib
import pandas as pd
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import FastAPI, Depends, HTTPException, Query, status, Response, Request
from rutas_fidelizacion import crear_router_fidelizacion
from rutas_cupones import crear_router_cupones
from importacion_consumos import PUNTOS_PERIODO, hoy_local, proteger_compra_manual
from modelos_fidelizacion import CodigoCuponPromocion
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import or_, func
import jwt
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from database import engine, SessionLocal
import models
import schemas
import security

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="API de IguanaTu", version="1.0.0")

# --- CARGAR CEREBRO DE INTELIGENCIA ARTIFICIAL ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, '..', 'ml', 'modelo_rf.joblib')

try:
    modelo_rf = joblib.load(MODEL_PATH)
    print("✅ Modelo Random Forest cargado en FastAPI")
except Exception as e:
    print(f"⚠️ No se pudo cargar el modelo ML: {e}")
    modelo_rf = None
# --------------------------------------------------

# Configuración de CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173", # Panel web
        "http://localhost:5174", # App cliente PWA
        "http://localhost",      # Capacitor Android
        "https://localhost"      # Capacitor Android
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Dependencia para conectar a la base de datos
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- SEGURIDAD CENTRALIZADA: JWT + comprobacion de roles en MySQL ---
# HTTPBearer agrega el candado a Swagger; sin token respondemos 401.
bearer_token = HTTPBearer(auto_error=False)


def _version_clave(clave_hash: str) -> str:
    # Al cambiar el hash, todos los JWT antiguos dejan de ser validos.
    # Nunca se incluye la contrasena ni el hash completo en el token.
    return hashlib.sha256(clave_hash.encode("utf-8")).hexdigest()[:20]


def exigir_usuario(
    credenciales: HTTPAuthorizationCredentials = Depends(bearer_token),
    db: Session = Depends(get_db),
):
    if credenciales is None:
        raise HTTPException(status_code=401, detail="Debes iniciar sesion")
    try:
        datos = jwt.decode(
            credenciales.credentials,
            security.SECRET_KEY,
            algorithms=[security.ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Sesion invalida o expirada")

    nombre = datos.get("sub")
    if not isinstance(nombre, str) or not nombre:
        raise HTTPException(status_code=401, detail="Credenciales invalidas")

    usuario = db.query(models.Usuario).filter(models.Usuario.username == nombre).first()
    # Comprobamos el rol ACTUAL de MySQL, no solamente el rol escrito en el JWT.
    if not usuario or not usuario.activo or usuario.rol not in ("admin", "cliente") or datos.get("rol") != usuario.rol:
        raise HTTPException(status_code=401, detail="Sesion no valida para este usuario")
    if usuario.rol == "cliente":
        perfil_seguro = db.query(models.Cliente).filter(models.Cliente.cedula == usuario.username).first()
        if perfil_seguro is None or perfil_seguro.archivado:
            raise HTTPException(status_code=401, detail="Cuenta no disponible")
    if datos.get("pv") != _version_clave(usuario.hashed_password):
        raise HTTPException(status_code=401, detail="Sesion antigua: inicia sesion nuevamente")
    return usuario


def exigir_administrador(usuario: models.Usuario = Depends(exigir_usuario)):
    if usuario.rol != "admin":
        raise HTTPException(status_code=403, detail="Se requiere el rol administrador")
    return usuario


def exigir_cliente(usuario: models.Usuario = Depends(exigir_usuario)):
    if usuario.rol != "cliente":
        raise HTTPException(status_code=403, detail="Se requiere el rol cliente")
    return usuario


@app.get("/")
def leer_raiz():
    return {"mensaje": "Backend de IguanaTu funcionando"}

@app.post("/auth/registro", status_code=410, deprecated=True)
def registro_manual_descontinuado(
    administrador: models.Usuario = Depends(exigir_administrador),
):
    """Se elimina el alta manual de contraseñas: usar POST /clientes + correo."""
    raise HTTPException(status_code=410, detail="Utiliza POS /clientes e invitación para que el titular cree su contraseña")


def _colacion_identificador(db: Session) -> str:
    return "BINARY" if db.get_bind().dialect.name == "sqlite" else "utf8mb4_0900_as_cs"


@app.post("/auth/login", response_model=schemas.Token)
def login(usuario: schemas.CredencialesLogin, db: Session = Depends(get_db)):

    identificador = usuario.username.strip()
    colacion = _colacion_identificador(db)
    db_usuario = None

    # 1. Inicio de sesión mediante correo verificado.
    if "@" in identificador:
        perfil = db.query(models.Cliente).filter(
            func.lower(models.Cliente.correo).collate(colacion) == identificador.lower(),
            models.Cliente.correo_verificado.is_(True),
            models.Cliente.archivado.is_(False),

        ).first()

        if perfil:
            db_usuario = db.query(models.Usuario).filter(
                models.Usuario.username == perfil.cedula,
                models.Usuario.rol == "cliente",
            ).first()

    else:
        # 2. Buscar nombre de usuario personalizado.
        perfil = db.query(models.Cliente).filter(

            models.Cliente.nombre_usuario.collate(colacion) == identificador,
            models.Cliente.archivado.is_(False),
        ).first()

        if perfil:

            db_usuario = db.query(models.Usuario).filter(
                models.Usuario.username == perfil.cedula,
                models.Usuario.rol == "cliente",
            ).first()
        else:
            # 3. Cédula o cuenta administrativa.
            db_usuario = db.query(models.Usuario).filter(
                models.Usuario.username.collate(colacion) == identificador
            ).first()

    if (
        not db_usuario
        or not db_usuario.activo
        or not security.verify_password(usuario.password, db_usuario.hashed_password)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contraseña incorrectos"
        )

    access_token = security.create_access_token(
        data={
            "sub": db_usuario.username,
            "rol": db_usuario.rol,
            "pv": _version_clave(db_usuario.hashed_password)
        }
    )

    return {"access_token": access_token, "token_type": "bearer"}


@app.post("/auth/activar")
def activar_cuenta(datos: schemas.ActivacionCuenta, db: Session = Depends(get_db)):
    """Activar una cuenta PWA y guardar el nombre de usuario."""

    huella = hashlib.sha256(datos.token.encode("utf-8")).hexdigest()

    cuenta = db.query(models.Usuario).filter(
        models.Usuario.token_activacion_hash == huella,
        models.Usuario.activo.is_(False),
    ).first()

    if (
        cuenta is None
        or cuenta.token_activacion_expira is None
        or cuenta.token_activacion_expira < _ahora()
    ):
        raise HTTPException(
            status_code=400,
            detail="Enlace invalido o vencido. Solicita uno nuevo al restaurante"
        )

    perfil = db.query(models.Cliente).filter(
        models.Cliente.cedula == cuenta.username
    ).first()

    if perfil is None or perfil.archivado:
        raise HTTPException(status_code=403, detail="Cuenta no disponible")

    if datos.password == cuenta.username:
        raise HTTPException(
            status_code=422,
            detail="Elige una contrasena distinta a tu cedula y a claves comunes"
        )

    nombre_usuario = datos.nombre_usuario

    if nombre_usuario:
        nombre_usuario = nombre_usuario.strip().lower()

        if nombre_usuario == cuenta.username.lower():
            raise HTTPException(
                status_code=422,
                detail="El nombre de usuario debe ser distinto a tu cedula"
            )

        usuario_existente = db.query(models.Usuario).filter(
            func.lower(models.Usuario.username) == nombre_usuario
        ).first()

        alias_existente = db.query(models.Cliente).filter(
            func.lower(models.Cliente.nombre_usuario) == nombre_usuario,
            models.Cliente.id != perfil.id
        ).first()

        if usuario_existente or alias_existente:
            raise HTTPException(
                status_code=409,
                detail="Este nombre de usuario ya esta ocupado"
            )

        perfil.nombre_usuario = nombre_usuario

    cuenta.hashed_password = security.get_password_hash(datos.password)
    cuenta.activo = True
    cuenta.token_activacion_hash = None
    cuenta.token_activacion_expira = None

    if perfil.correo and not invitaciones.direccion_ficticia(perfil.correo):
        perfil.correo_verificado = True

    db.commit()

    return {"mensaje": "Cuenta activada. Ya puedes iniciar sesion"}


def _preparar_enlace_activacion(cuenta):
    token = secrets.token_urlsafe(32)
    cuenta.token_activacion_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    cuenta.token_activacion_expira = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=24)
    return token


# Los cambios de correo se verifican ANTES de modificar el correo del perfil.
@app.put("/admin/clientes/{cedula}/correo")
def solicitar_cambio_correo(
    cedula: str, datos: schemas.SolicitudCambioCorreoAdmin,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    if not datos.identidad_verificada:
        raise HTTPException(status_code=403, detail="Verifica presencialmente la identidad y el comprobante antes de continuar")
    if not security.verify_password(datos.password_admin, administrador.hashed_password):
        raise HTTPException(status_code=403, detail="Confirma la contraseña del administrador")
    cliente = db.query(models.Cliente).filter(models.Cliente.cedula == cedula).first()
    if not cliente or cliente.archivado:
        raise HTTPException(status_code=404, detail="Cliente activo no encontrado")
    return _programar_verificacion_correo(db, cliente, datos.correo)


def _programar_verificacion_correo(db: Session, cliente: models.Cliente, correo: str):
    """Mismo flujo para admin y Mi cuenta: confirmación de propiedad por enlace."""
    if invitaciones.direccion_ficticia(correo):
        raise HTTPException(status_code=422, detail="Usa un correo real para recibir la verificación")
    if _correo_ocupado(db, correo, cliente.id) or db.query(models.Cliente).filter(
        func.lower(models.Cliente.correo_pendiente) == correo.lower(),
        models.Cliente.id != cliente.id,
    ).first():
        raise HTTPException(status_code=409, detail="El correo ya pertenece a otro perfil o está pendiente")
    if cliente.correo == correo and cliente.correo_verificado:
        raise HTTPException(status_code=409, detail="El correo ya está verificado")
    token = secrets.token_urlsafe(32)
    cliente.correo_pendiente = correo
    cliente.correo_verificacion_hash = _huella(token)
    cliente.correo_verificacion_expira = _ahora() + timedelta(hours=24)
    db.commit()
    enviado = invitaciones.enviar_verificacion_correo(correo, cliente.nombres, token)
    return {"mensaje": "Solicitud preparada; el correo anterior permanece intacto hasta confirmar",
            "estado_envio": _estado_envio(enviado)}


@app.put("/clientes/me/correo")
def solicitar_cambio_correo_propio(
    datos: schemas.SolicitudCambioCorreoPropio,
    db: Session = Depends(get_db),
    usuario: models.Usuario = Depends(exigir_cliente),
):
    # El cliente NO puede cambiar correo solo por saber una cédula.
    if not security.verify_password(datos.password_actual, usuario.hashed_password):
        raise HTTPException(status_code=403, detail="La contraseña actual no coincide")
    perfil = db.query(models.Cliente).filter(
        models.Cliente.cedula == usuario.username,
        models.Cliente.archivado.is_(False),
    ).first()
    if perfil is None:
        raise HTTPException(status_code=404, detail="Perfil no disponible")
    return _programar_verificacion_correo(db, perfil, datos.correo)


@app.post("/auth/verificar-correo")
def confirmar_cambio_correo(datos: schemas.VerificarCorreo, db: Session = Depends(get_db)):
    cliente = db.query(models.Cliente).filter(models.Cliente.correo_verificacion_hash == _huella(datos.token)).first()
    if (cliente is None or cliente.archivado or not cliente.correo_pendiente or
            not cliente.correo_verificacion_expira or cliente.correo_verificacion_expira < _ahora()):
        raise HTTPException(status_code=400, detail="Enlace de verificación inválido o vencido")
    if _correo_ocupado(db, cliente.correo_pendiente, cliente.id):
        raise HTTPException(status_code=409, detail="Correo ocupado por otro perfil")
    anterior = cliente.correo
    cliente.correo = cliente.correo_pendiente
    cliente.correo_verificado = True
    cliente.correo_pendiente = None
    cliente.correo_verificacion_hash = None
    cliente.correo_verificacion_expira = None
    # Para cuentas pendientes, enlazamos el nuevo correo y enviamos invitación.
    cuenta = db.query(models.Usuario).filter(models.Usuario.username == cliente.cedula, models.Usuario.rol == 'cliente').first()
    token_activacion = None
    if cuenta is not None and not cuenta.activo:
        token_activacion = _preparar_enlace_activacion(cuenta)
    # La confirmación invalida recuperaciones anteriores enviadas al correo previo.
    if cuenta is not None:
        cuenta.token_reset_hash = None
        cuenta.token_reset_expira = None
    db.commit()
    if anterior and anterior != cliente.correo:
        invitaciones.notificar_cambio_correo(anterior, cliente.nombres)
    enviado = (invitaciones.enviar_invitacion(cliente.correo, cliente.nombres, cliente.cedula, token_activacion)
               if token_activacion else True)
    return {"mensaje": "Correo confirmado" + (". Revisa el enlace de activación" if token_activacion else ""),
            "estado_envio": _estado_envio(enviado)}


@app.post("/admin/clientes/{cedula}/invitacion")
def reenviar_invitacion(
    cedula: str, db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    cliente = db.query(models.Cliente).filter(models.Cliente.cedula == cedula).first()
    if cliente is None or cliente.archivado:
        raise HTTPException(status_code=404, detail="Cliente activo no encontrado")
    if not cliente.correo or invitaciones.direccion_ficticia(cliente.correo):
        raise HTTPException(status_code=400, detail="Registra y verifica un correo real antes de invitar")
    cuenta = db.query(models.Usuario).filter(models.Usuario.username == cedula, models.Usuario.rol == "cliente").first()
    if cuenta is None:
        cuenta = models.Usuario(username=cedula, rol="cliente", activo=False,
                                hashed_password=security.get_password_hash(secrets.token_urlsafe(32)))
        db.add(cuenta)
    elif cuenta.activo:
        raise HTTPException(status_code=409, detail="Cuenta activa: utiliza Enviar recuperación")
    token = _preparar_enlace_activacion(cuenta)
    db.commit()
    enviado = invitaciones.enviar_invitacion(cliente.correo, cliente.nombres, cedula, token)
    return {"mensaje": "Invitación preparada", "estado_envio": _estado_envio(enviado),
            "correo_enviado": bool(enviado and os.getenv("IGUANATU_EMAIL_MODE") == "smtp")}


def _huella(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _ahora():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _correo_ocupado(db, correo: str, excluir_id: int | None = None) -> bool:
    consulta = db.query(models.Cliente).filter(func.lower(models.Cliente.correo) == correo.lower())
    if excluir_id is not None:
        consulta = consulta.filter(models.Cliente.id != excluir_id)
    return consulta.first() is not None


def _estado_envio(enviado):
    modo = os.getenv("IGUANATU_EMAIL_MODE", "disabled").lower()
    return ("correo_enviado" if enviado and modo == "smtp" else
            "simulado_en_terminal" if enviado and modo == "console" else "pendiente")


def _preparar_reset(cuenta):
    token = secrets.token_urlsafe(32)
    cuenta.token_reset_hash = _huella(token)
    cuenta.token_reset_expira = _ahora() + timedelta(minutes=30)
    return token


# Límite defensivo local: máx. tres solicitudes por cédula/IP cada 15 min.
# En producción distribuida complementar con limitador compartido en proxy/Redis.
_recuperaciones = defaultdict(list)
_recuperaciones_lock = Lock()


def _recuperacion_permitida(cedula: str, ip: str) -> bool:
    ahora = monotonic()
    with _recuperaciones_lock:
        for clave in (("cedula", cedula), ("ip", ip)):
            _recuperaciones[clave] = [t for t in _recuperaciones[clave] if ahora - t < 900]
        if (len(_recuperaciones[("cedula", cedula)]) >= 3 or
                len(_recuperaciones[("ip", ip)]) >= 6):
            return False
        _recuperaciones[("cedula", cedula)].append(ahora)
        _recuperaciones[("ip", ip)].append(ahora)
        return True


@app.post("/auth/solicitar-recuperacion")
def solicitar_recuperacion(datos: schemas.SolicitudRecuperacion, request: Request, db: Session = Depends(get_db)):
    """Respuesta neutra evita revelar qué cédulas tienen cuenta. Aplicar rate-limit adicional."""
    respuesta = {"mensaje": "Si existe una cuenta activa con correo verificado, recibirás instrucciones"}

    if not _recuperacion_permitida(datos.identificador, request.client.host if request.client else "desconocida"):
        return respuesta

    identificador = datos.identificador.strip()

    if "@" in identificador:
        perfil = db.query(models.Cliente).filter(
            func.lower(models.Cliente.correo).collate(_colacion_identificador(db)) == identificador.lower(),
            models.Cliente.correo_verificado.is_(True),
            models.Cliente.archivado.is_(False),
        ).first()
    else:
        perfil = db.query(models.Cliente).filter(
            models.Cliente.cedula == identificador,
            models.Cliente.archivado.is_(False),
        ).first()

    cuenta = (db.query(models.Usuario).filter(
        models.Usuario.username == perfil.cedula,
        models.Usuario.rol == 'cliente',
    ).first() if perfil else None)

    if not cuenta or not cuenta.activo or not perfil or not perfil.correo_verificado or invitaciones.direccion_ficticia(perfil.correo):
        return respuesta

    token = _preparar_reset(cuenta)
    db.commit()
    invitaciones.enviar_restablecimiento(perfil.correo, perfil.nombres, perfil.cedula, token)

    return respuesta


@app.post("/admin/clientes/{cedula}/enviar-recuperacion")
def admin_enviar_recuperacion(
    cedula: str, db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    perfil = db.query(models.Cliente).filter(models.Cliente.cedula == cedula, models.Cliente.archivado.is_(False)).first()
    cuenta = db.query(models.Usuario).filter(models.Usuario.username == cedula, models.Usuario.rol == 'cliente').first()
    if not perfil or not cuenta or not cuenta.activo or not perfil.correo_verificado or invitaciones.direccion_ficticia(perfil.correo):
        raise HTTPException(status_code=409, detail="Cliente sin cuenta activa y correo verificado")
    token = _preparar_reset(cuenta)
    db.commit()
    enviado = invitaciones.enviar_restablecimiento(perfil.correo, perfil.nombres, cedula, token)
    return {"mensaje": "Recuperación preparada; la contraseña actual no se envía",
            "estado_envio": _estado_envio(enviado)}


@app.post("/auth/confirmar-recuperacion")
def confirmar_recuperacion(datos: schemas.ConfirmarRecuperacion, db: Session = Depends(get_db)):
    cuenta = db.query(models.Usuario).filter(models.Usuario.token_reset_hash == _huella(datos.token), models.Usuario.activo.is_(True)).first()
    if not cuenta or not cuenta.token_reset_expira or cuenta.token_reset_expira < _ahora():
        raise HTTPException(status_code=400, detail="Enlace de recuperación inválido o vencido")
    if datos.password == cuenta.username:
        raise HTTPException(status_code=422, detail="No uses tu cédula ni contraseñas comunes")
    perfil = db.query(models.Cliente).filter(models.Cliente.cedula == cuenta.username, models.Cliente.archivado.is_(False)).first()
    if perfil is None:
        raise HTTPException(status_code=403, detail="Cuenta no disponible")
    cuenta.hashed_password = security.get_password_hash(datos.password)
    cuenta.token_reset_hash = None
    cuenta.token_reset_expira = None
    db.commit()
    return {"mensaje": "Contraseña actualizada. Inicia sesión nuevamente"}


# Archivar no es borrar físicamente: conserva compras, saldo, cupones y auditoría.
@app.delete("/admin/clientes/{cedula}")
def archivar_cliente(
    cedula: str, db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    cliente = db.query(models.Cliente).filter(models.Cliente.cedula == cedula).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    if cliente.archivado:
        raise HTTPException(status_code=409, detail="Cliente ya estaba archivado")
    cliente.archivado = True
    cliente.archivado_en = _ahora()
    cuenta = db.query(models.Usuario).filter(models.Usuario.username == cedula, models.Usuario.rol == 'cliente').first()
    if cuenta:
        cuenta.activo = False
        cuenta.token_activacion_hash = None
        cuenta.token_activacion_expira = None
        cuenta.token_reset_hash = None
        cuenta.token_reset_expira = None
    cliente.correo_pendiente = None
    cliente.correo_verificacion_hash = None
    cliente.correo_verificacion_expira = None
    db.commit()
    return {"mensaje": "Cliente archivado. Historial y puntos conservados"}


@app.get("/admin/clientes/archivados")
def listar_archivados(
    db: Session = Depends(get_db), administrador: models.Usuario = Depends(exigir_administrador),
):
    return db.query(models.Cliente).filter(models.Cliente.archivado.is_(True)).order_by(models.Cliente.id.desc()).all()


@app.post("/admin/clientes/{cedula}/restaurar")
def restaurar_cliente(
    cedula: str, db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    cliente = db.query(models.Cliente).filter(models.Cliente.cedula == cedula, models.Cliente.archivado.is_(True)).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente archivado no encontrado")
    cliente.archivado = False
    cliente.archivado_en = None
    # Cuenta sigue pendiente de reactivación, pero los puntos y compras permanecen.
    db.commit()
    return {"mensaje": "Cliente restaurado. Reenvía invitación si necesita acceso a la app"}


@app.get("/auth/me")
def obtener_usuario_actual(usuario: models.Usuario = Depends(exigir_usuario)):
    """Permite que React compruebe el rol sin confiar en el login visual."""
    return {"username": usuario.username, "rol": usuario.rol}


@app.put("/auth/cambiar-password")
def cambiar_password_propio(
    datos: schemas.CambioPasswordPropia,
    db: Session = Depends(get_db),
    usuario: models.Usuario = Depends(exigir_usuario),
):
    if not security.verify_password(datos.password_actual, usuario.hashed_password):
        raise HTTPException(status_code=400, detail="La contrasena actual es incorrecta")
    if datos.password_actual == datos.password_nueva:
        raise HTTPException(status_code=400, detail="La nueva contrasena debe ser diferente")
    if datos.password_nueva == usuario.username:
        raise HTTPException(status_code=422, detail="No uses tu cedula ni una clave comun como contrasena")
    usuario.hashed_password = security.get_password_hash(datos.password_nueva)
    db.commit()
    return {"mensaje": "Contrasena actualizada. Vuelve a iniciar sesion."}




# ================================================================
# M08: niveles dinamicos calculados a partir de acumulaciones verificadas.
# No se usan saldos: canjear puntos no cambia el nivel alcanzado.
# Bandas académicas configuradas para la demostración; acordar con IguanaTu.
# ================================================================
NIVELES = (("Basico", 0), ("Bronce", 100), ("Plata", 250), ("Oro", 500), ("Diamante", 1000))
ORDEN_NIVELES = {nombre: i for i, (nombre, _) in enumerate(NIVELES)}


def nivel_por_puntos(puntos: int) -> str:
    return next(nombre for nombre, minimo in reversed(NIVELES) if puntos >= minimo)


def acumulaciones_por_clientes(db: Session, ids=None) -> dict[int, int]:
    q = (db.query(models.MovimientoPunto.cliente_id,
                  func.coalesce(func.sum(models.MovimientoPunto.cantidad), 0))
         .filter(models.MovimientoPunto.tipo.in_(("acumulacion", PUNTOS_PERIODO))))
    if ids is not None:
        if not ids:
            return {}
        q = q.filter(models.MovimientoPunto.cliente_id.in_(ids))
    return {id_: max(0, int(puntos)) for id_, puntos in q.group_by(models.MovimientoPunto.cliente_id).all()}


def nivel_de_cliente(db: Session, cliente_id: int) -> tuple[str, int]:
    puntos = acumulaciones_por_clientes(db, [cliente_id]).get(cliente_id, 0)
    return nivel_por_puntos(puntos), puntos


def promocion_compatible(nivel_cliente: str, nivel_minimo: str) -> bool:
    return ORDEN_NIVELES.get(nivel_cliente, 0) >= ORDEN_NIVELES.get(nivel_minimo or "Basico", 0)


def cliente_con_nivel(cliente, puntos_historicos: int) -> dict:
    return {
        "id": cliente.id, "nombres": cliente.nombres, "apellidos": cliente.apellidos,
        "cedula": cliente.cedula, "telefono": cliente.telefono, "correo": cliente.correo,
        "correo_verificado": cliente.correo_verificado, "archivado": cliente.archivado,
        "puntos_acumulados": cliente.puntos_acumulados,
        "nivel_fidelizacion": nivel_por_puntos(puntos_historicos),
        "puntos_historicos": puntos_historicos,
    }


@app.get("/clientes/me", response_model=schemas.ClienteResponse)
def consultar_mi_perfil(
    response: Response,
    usuario: models.Usuario = Depends(exigir_cliente),
    db: Session = Depends(get_db),
):
    """Cliente autenticado: solo su perfil, nunca el directorio completo."""
    response.headers["Cache-Control"] = "no-store"
    # En IguanaTu el nombre de usuario del cliente es su cedula.
    perfil = db.query(models.Cliente).filter(models.Cliente.cedula == usuario.username).first()
    if perfil is None:
        raise HTTPException(status_code=404, detail="No existe un perfil de cliente asociado a esta cuenta")
    nivel, puntos_historicos = nivel_de_cliente(db, perfil.id)
    return cliente_con_nivel(perfil, puntos_historicos)


@app.post("/clientes", response_model=schemas.ClienteRegistroResponse, status_code=201)
def crear_cliente(
    cliente: schemas.ClienteCreate,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    """Alta unica: perfil + cuenta PWA pendiente, siempre en una transaccion."""
    if db.query(models.Cliente).filter(models.Cliente.cedula == cliente.cedula).first():
        raise HTTPException(status_code=409, detail="La cedula ya esta registrada")
    if db.query(models.Usuario).filter(models.Usuario.username == cliente.cedula).first():
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con esta cedula")
    if cliente.correo and _correo_ocupado(db, cliente.correo):
        raise HTTPException(status_code=409, detail="El correo ya está vinculado a otro cliente")
    nuevo_cliente = models.Cliente(**cliente.model_dump(), puntos_acumulados=0, correo_verificado=False, archivado=False)
    cuenta = models.Usuario(username=cliente.cedula, rol="cliente", activo=False,
                            hashed_password=security.get_password_hash(secrets.token_urlsafe(32)))
    db.add(nuevo_cliente)
    db.add(cuenta)
    token = _preparar_enlace_activacion(cuenta) if nuevo_cliente.correo else None
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(nuevo_cliente)
    enviado = invitaciones.enviar_invitacion(nuevo_cliente.correo, nuevo_cliente.nombres, nuevo_cliente.cedula, token) if token else False
    modo = os.getenv("IGUANATU_EMAIL_MODE", "disabled").lower()
    estado_envio = _estado_envio(enviado)
    return {**cliente.model_dump(), "id": nuevo_cliente.id,
            "puntos_acumulados": nuevo_cliente.puntos_acumulados,
            "estado_pwa": "pendiente_activacion", "correo_enviado": estado_envio == "correo_enviado",
            "estado_envio": estado_envio}

@app.get("/clientes", response_model=list[schemas.ClienteResponse])
def listar_clientes(
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    clientes = db.query(models.Cliente).filter(models.Cliente.archivado.is_(False)).all()
    acumulados = acumulaciones_por_clientes(db, [c.id for c in clientes])
    return [cliente_con_nivel(c, acumulados.get(c.id, 0)) for c in clientes]

@app.post("/compras", response_model=schemas.CompraResponse, deprecated=True)
def registrar_compra(
    compra: schemas.CompraCreate,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    """Registrar compra, saldo y movimiento relacionado en una misma transaccion."""
    try:
        # Bloqueamos el registro para evitar perder puntos ante compras simultaneas.
        db_cliente = (db.query(models.Cliente)
                      .filter(models.Cliente.id == compra.cliente_id)
                      .with_for_update().first())
        if not db_cliente or db_cliente.archivado:
            raise HTTPException(status_code=404, detail="Cliente activo no encontrado")
        proteger_compra_manual(db, db_cliente.id)

        parametro = db.query(models.Parametro).first()
        if not parametro:
            parametro = models.Parametro(puntos_por_dolar=1, umbral_riesgo_alto=0.7)
            db.add(parametro)
            db.flush()  # Sin commit intermedio: todo se guardara junto.

        nueva_compra = models.Compra(
            cliente_id=compra.cliente_id,
            monto_total=compra.monto_total,
            detalle=compra.detalle,
        )
        db.add(nueva_compra)
        db.flush()  # Genera compra.id ANTES de guardar el movimiento.

        # Conserva la regla de puntos enteros del POS actual.
        puntos_ganados = int(
            Decimal(str(compra.monto_total)) * Decimal(str(parametro.puntos_por_dolar))
        )
        db_cliente.puntos_acumulados = (db_cliente.puntos_acumulados or 0) + puntos_ganados

        nuevo_movimiento = models.MovimientoPunto(
            cliente_id=compra.cliente_id,
            compra_id=nueva_compra.id,  # Relacion exacta con la venta.
            cantidad=puntos_ganados,
            tipo="acumulacion",
        )
        db.add(nuevo_movimiento)
        db.commit()  # Compra, puntos y movimiento atomicos.
        db.refresh(nueva_compra)
    except Exception:
        db.rollback()
        raise

    return schemas.CompraResponse(
        id=nueva_compra.id,
        cliente_id=nueva_compra.cliente_id,
        monto_total=nueva_compra.monto_total,
        detalle=nueva_compra.detalle,
        puntos_ganados=puntos_ganados,
    )



# =============================================================
# MEJORA 07: catalogo administrado, ventas calculadas por el servidor
# =============================================================

def _producto_json(producto):
    return {
        "id": producto.id,
        "codigo": producto.codigo,
        "nombre": producto.nombre,
        "categoria": producto.categoria,
        "descripcion": producto.descripcion,
        "precio": str(producto.precio),
        "tipo_producto": producto.tipo_producto,
        "presentacion": producto.presentacion,
        "alergenos": producto.alergenos,
        "tiempo_preparacion_min": producto.tiempo_preparacion_min,
        "activo": bool(producto.activo),
    }


def _linea_json(linea):
    return {
        "producto_id": linea.producto_id,
        "codigo": linea.codigo_producto,
        "nombre": linea.nombre_producto,
        "categoria": linea.categoria_producto,
        "cantidad": linea.cantidad,
        "precio_unitario": str(linea.precio_unitario),
        "subtotal": str(linea.subtotal),
    }


@app.get("/productos")
def obtener_productos(
    incluir_inactivos: bool = False,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    consulta = db.query(models.Producto)
    if not incluir_inactivos:
        consulta = consulta.filter(models.Producto.activo.is_(True))
    return [_producto_json(p) for p in consulta.order_by(models.Producto.categoria, models.Producto.nombre).all()]


@app.post("/productos", status_code=201)
def crear_producto(
    datos: schemas.ProductoCreate,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    codigo = datos.codigo.strip().upper()
    if db.query(models.Producto).filter(models.Producto.codigo == codigo).first():
        raise HTTPException(status_code=409, detail="Ya existe un producto con ese código")
    producto = models.Producto(**{**datos.model_dump(), "codigo": codigo, "activo": True})
    db.add(producto)
    try:
        db.commit()
        db.refresh(producto)
    except Exception:
        db.rollback()
        raise
    return _producto_json(producto)


@app.patch("/productos/{producto_id}")
def modificar_producto(
    producto_id: int,
    datos: schemas.ProductoUpdate,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    producto = db.query(models.Producto).filter(models.Producto.id == producto_id).with_for_update().first()
    if producto is None:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    cambios = datos.model_dump(exclude_unset=True)
    if any(v is None for v in cambios.values()):
        raise HTTPException(status_code=422, detail="No se aceptan campos vacíos")
    for campo, valor in cambios.items():
        setattr(producto, campo, valor)
    try:
        db.commit()
        db.refresh(producto)
    except Exception:
        db.rollback()
        raise
    return _producto_json(producto)


@app.post("/compras-catalogo", status_code=201)
def registrar_compra_catalogo(
    datos: schemas.CompraCatalogoCreate,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    """Total calculado a partir de precios en MySQL; compra, detalle y puntos atomicos."""
    try:
        cliente = (db.query(models.Cliente)
                   .filter(models.Cliente.id == datos.cliente_id)
                   .with_for_update().first())
        if cliente is None or cliente.archivado:
            raise HTTPException(status_code=404, detail="Cliente activo no encontrado")
        proteger_compra_manual(db, cliente.id)

        ids = [linea.producto_id for linea in datos.items]
        productos = (db.query(models.Producto)
                     .filter(models.Producto.id.in_(ids))
                     .order_by(models.Producto.id).with_for_update().all())
        por_id = {producto.id: producto for producto in productos}
        if len(por_id) != len(ids) or any(not por_id[id_].activo for id_ in ids if id_ in por_id):
            raise HTTPException(status_code=409, detail="Algún producto no existe o ya no está disponible. Actualiza el catálogo")

        parametro = db.query(models.Parametro).first()
        if parametro is None:
            parametro = models.Parametro(puntos_por_dolar=1, umbral_riesgo_alto=0.7)
            db.add(parametro)
            db.flush()

        preparadas = []
        total = Decimal("0.00")
        for item in datos.items:
            producto = por_id[item.producto_id]
            precio = Decimal(str(producto.precio)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            subtotal = (precio * item.cantidad).quantize(Decimal("0.01"))
            total += subtotal
            preparadas.append((producto, item.cantidad, precio, subtotal))

        total = total.quantize(Decimal("0.01"))
        if total <= 0 or total > Decimal("999999.99"):
            raise HTTPException(status_code=422, detail="El total está fuera del rango permitido")

        descripcion = " + ".join(f"{cantidad} {producto.nombre}" for producto, cantidad, _, _ in preparadas)
        if len(descripcion) > 255:
            raise HTTPException(status_code=422, detail="Demasiados productos para el resumen; divide la venta")

        compra = models.Compra(cliente_id=cliente.id, detalle=descripcion, monto_total=float(total))
        db.add(compra)
        db.flush()
        detalles = [models.DetalleCompra(
            compra_id=compra.id,
            producto_id=producto.id,
            codigo_producto=producto.codigo,
            nombre_producto=producto.nombre,
            categoria_producto=producto.categoria,
            cantidad=cantidad,
            precio_unitario=precio,
            subtotal=subtotal,
        ) for producto, cantidad, precio, subtotal in preparadas]
        db.add_all(detalles)

        puntos = int(total * Decimal(str(parametro.puntos_por_dolar)))
        cliente.puntos_acumulados = (cliente.puntos_acumulados or 0) + puntos
        db.add(models.MovimientoPunto(cliente_id=cliente.id, compra_id=compra.id,
                                     tipo="acumulacion", cantidad=puntos))
        db.commit()
        db.refresh(compra)
        return {
            "id": compra.id,
            "cliente_id": cliente.id,
            "detalle": descripcion,
            "monto_total": float(total),
            "puntos_ganados": puntos,
            "items": [_linea_json(d) for d in detalles],
        }
    except Exception:
        db.rollback()
        raise


@app.get("/compras/{compra_id}/productos")
def detalle_productos_compra(
    compra_id: int,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    compra = db.query(models.Compra).filter(models.Compra.id == compra_id).first()
    if compra is None:
        raise HTTPException(status_code=404, detail="Compra no encontrada")
    detalles = db.query(models.DetalleCompra).filter(models.DetalleCompra.compra_id == compra.id).order_by(models.DetalleCompra.id).all()
    return {"compra_id": compra.id,
            "historica_sin_desglose": not bool(detalles),
            "items": [_linea_json(d) for d in detalles]}


@app.get("/compras-historial")
def consultar_historial_ventas(
    pagina: int = Query(1, ge=1),
    limite: int = Query(15, ge=1, le=100),
    buscar: str = Query("", max_length=100),
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    """Historial paginado que no altera compras ni puntos existentes."""
    consulta = db.query(models.Compra, models.Cliente).join(
        models.Cliente, models.Cliente.id == models.Compra.cliente_id
    )
    if buscar.strip():
        patron = f"%{buscar.strip()}%"
        consulta = consulta.filter(or_(
            models.Cliente.cedula.ilike(patron),
            models.Cliente.nombres.ilike(patron),
            models.Cliente.apellidos.ilike(patron),
            (models.Cliente.nombres + " " + models.Cliente.apellidos).ilike(patron),
            models.Compra.detalle.ilike(patron),
        ))

    total = consulta.count()
    compras = (consulta.order_by(models.Compra.fecha.desc(), models.Compra.id.desc())
               .offset((pagina - 1) * limite).limit(limite).all())

    # Solo movimientos asociados por FK. No inferimos puntos historicos por monto.
    ids_pagina = [compra.id for compra, _ in compras]
    puntos_por_compra = {}
    if ids_pagina:
        movimientos = (
            db.query(
                models.MovimientoPunto.compra_id,
                func.sum(models.MovimientoPunto.cantidad),
            )
            .filter(
                models.MovimientoPunto.compra_id.in_(ids_pagina),
                models.MovimientoPunto.tipo == "acumulacion",
            )
            .group_by(models.MovimientoPunto.compra_id)
            .all()
        )
        puntos_por_compra = {compra_id: int(total) for compra_id, total in movimientos}

    resultado = []
    for compra, cliente in compras:
        resultado.append({
            "compra_id": compra.id,
            "fecha": compra.fecha,
            "cedula": cliente.cedula,
            "cliente": f"{cliente.nombres} {cliente.apellidos}",
            "detalle": compra.detalle,
            "monto_total": round(float(compra.monto_total), 2),
            # None significa compra antigua sin movimiento asociado y verificable.
            "puntos_ganados": puntos_por_compra.get(compra.id),
            "saldo_actual": cliente.puntos_acumulados,
        })
    return {
        "registros": resultado,
        "total": total,
        "pagina": pagina,
        "limite": limite,
        "total_paginas": max(1, (total + limite - 1) // limite),
        "nota_puntos": "Los puntos se leen de movimientos asociados mediante compra_id. Sin vinculo = historico no comprobable.",
    }


# --- NUEVO ENDPOINT DE INTELIGENCIA ARTIFICIAL ---
@app.get("/analisis-riesgo")
def obtener_analisis_riesgo(
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    if not modelo_rf:
        raise HTTPException(status_code=500, detail="Modelo ML no disponible")
        
    # Extraer compras para el análisis RFM
    query = "SELECT cliente_id, monto_total, fecha FROM compras"
    df_compras = pd.read_sql(query, engine)
    
    if df_compras.empty:
        return []

    # Calcular RFM
    df_compras['fecha'] = pd.to_datetime(df_compras['fecha'])
    fecha_actual = datetime.now(timezone.utc).replace(tzinfo=None)
    
    rfm = df_compras.groupby('cliente_id').agg(
        recencia=('fecha', lambda x: (fecha_actual - x.max()).days),
        frecuencia=('cliente_id', 'count'),
        monetario=('monto_total', 'mean')
    ).reset_index()

    # Predicción
    X = rfm[['recencia', 'frecuencia', 'monetario']]
    probabilidades = modelo_rf.predict_proba(X)[:, 1] 
    rfm['prob_riesgo'] = probabilidades

    # Armar la respuesta cruzando datos
    resultados = []
    clientes_db = db.query(models.Cliente).all()
    clientes_dict = {c.id: c for c in clientes_db}
    # Una sola consulta para las acumulaciones, no miles de consultas por cliente.
    puntos_historicos_por_id = acumulaciones_por_clientes(db, [c.id for c in clientes_db])

    for _, row in rfm.iterrows():
        c_id = int(row['cliente_id'])
        cliente = clientes_dict.get(c_id)
        if cliente and not cliente.archivado:
            prob = float(row['prob_riesgo'])
            
            # Semáforo de colores
            if prob >= 0.70:
                nivel = "Alto"
            elif prob >= 0.40:
                nivel = "Medio"
            else:
                nivel = "Bajo"
                
            puntos_historicos = puntos_historicos_por_id.get(c_id, 0)
            nivel_cliente = nivel_por_puntos(puntos_historicos)
            if nivel == "Alto":
                accion = "Revisar el historial y considerar una oferta de retorno individual"
            elif nivel == "Medio":
                accion = "Dar seguimiento y ofrecer beneficios compatibles con su nivel"
            else:
                accion = "Mantener contacto y reforzar los beneficios de fidelización"
            motivo = (f"Última compra hace {max(0, int(row['recencia']))} días; "
                      f"{int(row['frecuencia'])} compras registradas; "
                      f"gasto medio ${float(row['monetario']):.2f}. "
                      "El riesgo es demostrativo y proviene de un modelo entrenado con etiquetas sintéticas.")
            resultados.append({
                "nivel_fidelizacion": nivel_cliente,
                "puntos_historicos": puntos_historicos,
                "accion_sugerida": accion,
                "explicacion_rfm": motivo,
                "prediccion_demostrativa": True,
                "cliente_id": c_id,
                "cedula": cliente.cedula,
                "nombres": f"{cliente.nombres} {cliente.apellidos}",
                "recencia_dias": int(row['recencia']),
                "frecuencia_compras": int(row['frecuencia']),
                "gasto_promedio": round(float(row['monetario']), 2),
                "probabilidad_abandono": round(prob * 100, 2),
                "nivel_riesgo": nivel
            })
    
    # Ordenar mostrando los de más alto riesgo arriba
    resultados = sorted(resultados, key=lambda x: x['probabilidad_abandono'], reverse=True)
    return resultados



# ================================================================
# MEJORA 04: PROMOCIONES + CANJE DE PUNTOS
# La PWA aun no canjea: por ahora, el administrador gestiona canjes.
# ================================================================

def _promocion_respuesta(promocion):
    return {
        "id": promocion.id,
        "nombre": promocion.nombre,
        "descripcion": promocion.descripcion,
        "costo_puntos": promocion.costo_puntos,
        "nivel_minimo": promocion.nivel_minimo or "Basico",
        "activa": promocion.activa,
    }


@app.get("/promociones")
def listar_promociones(
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    return [_promocion_respuesta(p) for p in db.query(models.Promocion).order_by(models.Promocion.id.desc()).all()]


@app.post("/promociones", status_code=201)
def crear_promocion(
    nueva: schemas.PromocionCreate,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    nombre, descripcion = nueva.nombre.strip(), nueva.descripcion.strip()
    if len(nombre) < 3 or len(descripcion) < 3:
        raise HTTPException(status_code=422, detail="Nombre y descripcion deben tener al menos 3 caracteres")
    promocion = models.Promocion(
        nombre=nombre, descripcion=descripcion, costo_puntos=nueva.costo_puntos,
        nivel_minimo=nueva.nivel_minimo, activa=True,
    )
    db.add(promocion)
    db.commit()
    db.refresh(promocion)
    return _promocion_respuesta(promocion)


@app.patch("/promociones/{promocion_id}/estado")
def cambiar_estado_promocion(
    promocion_id: int,
    cambio: schemas.PromocionEstado,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    promocion = db.query(models.Promocion).filter(models.Promocion.id == promocion_id).first()
    if promocion is None:
        raise HTTPException(status_code=404, detail="Promocion no encontrada")
    promocion.activa = cambio.activa
    db.commit()
    return _promocion_respuesta(promocion)


@app.get("/promociones/para-cliente/{cedula}")
def promociones_por_cedula(
    cedula: str,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    """Consulta en mostrador; no altera saldo ni emite cupones."""
    cliente = db.query(models.Cliente).filter(models.Cliente.cedula == cedula,
                                               models.Cliente.archivado.is_(False)).first()
    if cliente is None:
        raise HTTPException(status_code=404, detail="Cliente activo no encontrado")
    nivel, historicos = nivel_de_cliente(db, cliente.id)
    saldo = int(cliente.puntos_acumulados or 0)
    promociones = db.query(models.Promocion).filter(models.Promocion.activa.is_(True)).order_by(models.Promocion.id).all()
    cupones_activos = cupones_promocion.habilitado(db)
    if cupones_activos:
        reservadas = cupones_promocion.promociones_cumple(db)
        promociones = [p for p in promociones if p.id not in reservadas]
    estados = cupones_promocion.datos_catalogo(db, cliente.id, promociones, hoy_local()) if cupones_activos else {}
    disponibles = []
    for promocion in promociones:
        nivel_ok = promocion_compatible(nivel, promocion.nivel_minimo)
        puntos_ok = saldo >= int(promocion.costo_puntos or 0)
        estado = estados.get(promocion.id, {})
        pendiente = estado.get("cupon_pendiente_id")
        desde = estado.get("disponible_desde")
        disponibles.append({**_promocion_respuesta(promocion),
            "puede_canjear": bool(pendiente or (nivel_ok and puntos_ok and desde is None)),
            "cumple_nivel": nivel_ok, "cumple_puntos": puntos_ok,
            "cupon_pendiente_id": pendiente,
            "motivo": ("Cupón pendiente de entregar" if pendiente else
                       f"Disponible desde {desde}" if desde else
                       "Disponible" if nivel_ok and puntos_ok else
                       f"Requiere nivel {promocion.nivel_minimo}" if not nivel_ok else
                       f"Faltan {int(promocion.costo_puntos or 0)-saldo} puntos")})
    return {"cliente_id": cliente.id, "cliente": f"{cliente.nombres} {cliente.apellidos}",
            "cedula": cliente.cedula, "nivel": nivel, "puntos_historicos": historicos,
            "saldo": saldo, "promociones": disponibles}


@app.post("/canjes", status_code=201)
def canjear_puntos(
    canje: schemas.CanjeCreate,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    if cupones_promocion.habilitado(db):
        return cupones_promocion.emitir(db, canje.cliente_id, canje.promocion_id,
                                      nivel_de_cliente, promocion_compatible)
    # El saldo se bloquea en MySQL hasta confirmar o revertir la operacion.
    # Esto evita que dos canjes simultaneos gasten los mismos puntos.
    try:
        cliente = (db.query(models.Cliente)
                   .filter(models.Cliente.id == canje.cliente_id)
                   .with_for_update().first())
        if cliente is None or cliente.archivado:
            raise HTTPException(status_code=404, detail="Cliente activo no encontrado")

        promocion = (db.query(models.Promocion)
                     .filter(models.Promocion.id == canje.promocion_id).first())
        if promocion is None:
            raise HTTPException(status_code=404, detail="Promocion no encontrada")
        if not promocion.activa:
            raise HTTPException(status_code=409, detail="Esta promocion no esta activa")
        nivel_cliente, puntos_historicos = nivel_de_cliente(db, cliente.id)
        if not promocion_compatible(nivel_cliente, promocion.nivel_minimo):
            raise HTTPException(status_code=409, detail=f"Promoción exclusiva desde nivel {promocion.nivel_minimo}")
        costo = promocion.costo_puntos
        if costo is None or costo <= 0:
            raise HTTPException(status_code=409, detail="Esta promocion tiene un costo invalido")
        saldo_anterior = cliente.puntos_acumulados or 0
        if saldo_anterior < costo:
            raise HTTPException(status_code=409, detail="Puntos insuficientes para este canje")

        cliente.puntos_acumulados = saldo_anterior - costo
        movimiento = models.MovimientoPunto(
            cliente_id=cliente.id, compra_id=None, cantidad=costo, tipo="canje",
        )
        db.add(movimiento)
        cupon = models.Cupon(
            cliente_id=cliente.id, promocion_id=promocion.id, estado="disponible",
        )
        db.add(cupon)
        db.flush()
        respuesta = {
            "cliente_id": cliente.id, "cliente": f"{cliente.nombres} {cliente.apellidos}",
            "promocion": promocion.nombre, "costo_puntos": costo,
            "saldo_anterior": saldo_anterior,
            "saldo_actual": cliente.puntos_acumulados,
            "movimiento_id": movimiento.id, "cupon_id": cupon.id,
            "cupon_estado": cupon.estado,
        }
        db.commit()
        return respuesta
    except Exception:
        db.rollback()
        raise


@app.get("/cupones")
def listar_cupones(
    cliente_id: int | None = Query(None, gt=0),
    limite: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    consulta = (db.query(models.Cupon, models.Cliente, models.Promocion)
                .join(models.Cliente, models.Cliente.id == models.Cupon.cliente_id)
                .join(models.Promocion, models.Promocion.id == models.Cupon.promocion_id))
    if cliente_id is not None:
        consulta = consulta.filter(models.Cupon.cliente_id == cliente_id)
    filas = consulta.order_by(models.Cupon.id.desc()).limit(limite).all()
    ids = [cupon.id for cupon, _, _ in filas]
    codigos = set()
    if ids and cupones_promocion.habilitado(db):
        codigos = {i for (i,) in db.query(CodigoCuponPromocion.cupon_id).filter(CodigoCuponPromocion.cupon_id.in_(ids))}
    return [{
        "id": cupon.id, "cliente_id": cliente.id,
        "cliente": f"{cliente.nombres} {cliente.apellidos}",
        "cedula": cliente.cedula, "promocion": promocion.nombre,
        "estado": cupon.estado, "fecha_emision": cupon.fecha_emision,
        "requiere_codigo": cupon.id in codigos,
    } for cupon, cliente, promocion in filas]


@app.post("/cupones/{cupon_id}/usar")
def usar_cupon(
    cupon_id: int,
    db: Session = Depends(get_db),
    administrador: models.Usuario = Depends(exigir_administrador),
):
    # Usar el cupon no descuenta puntos por segunda vez.
    cupones_activos = cupones_promocion.habilitado(db)
    try:
        if cupones_activos:
            cupones_promocion.bloquear_configuracion(db)
        cupon = (db.query(models.Cupon)
                 .filter(models.Cupon.id == cupon_id)
                 .with_for_update().first())
        if cupon is None:
            raise HTTPException(status_code=404, detail="Cupon no encontrado")
        if cupon.estado != "disponible":
            raise HTTPException(status_code=409, detail="Este cupon no esta disponible")
        if cupones_activos and db.get(CodigoCuponPromocion, cupon_id) is not None:
            raise HTTPException(status_code=409, detail="Confirma la entrega usando el código del cupón")
        cupon.estado = "canjeado"
        db.commit()
        return {"id": cupon.id, "estado": cupon.estado, "mensaje": "Cupon utilizado correctamente"}
    except Exception:
        db.rollback()
        raise


# ================================================================
# MEJORA 05: API DE SOLO LECTURA PARA LA APP DEL CLIENTE
# Todas las consultas parten de la cedula del JWT validado en MySQL.
# No se admite cliente_id enviado por el navegador.
# ================================================================

def _perfil_cliente_autenticado(db: Session, usuario: models.Usuario):
    perfil = (db.query(models.Cliente)
              .filter(models.Cliente.cedula == usuario.username).first())
    if perfil is None:
        raise HTTPException(status_code=404, detail="La cuenta no tiene un perfil de cliente")
    return perfil


@app.get("/clientes/me/compras")
def mis_compras(
    response: Response,
    pagina: int = Query(1, ge=1),
    limite: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    usuario: models.Usuario = Depends(exigir_cliente),
):
    """Compras personales y puntos comprobables por compra_id."""
    response.headers["Cache-Control"] = "no-store"
    perfil = _perfil_cliente_autenticado(db, usuario)
    consulta = db.query(models.Compra).filter(models.Compra.cliente_id == perfil.id)
    total = consulta.count()
    compras = (consulta.order_by(models.Compra.fecha.desc(), models.Compra.id.desc())
               .offset((pagina - 1) * limite).limit(limite).all())
    ids = [compra.id for compra in compras]
    puntos = {}
    if ids:
        filas = (db.query(models.MovimientoPunto.compra_id,
                         func.sum(models.MovimientoPunto.cantidad))
                 .filter(models.MovimientoPunto.cliente_id == perfil.id,
                         models.MovimientoPunto.compra_id.in_(ids),
                         models.MovimientoPunto.tipo == "acumulacion")
                 .group_by(models.MovimientoPunto.compra_id).all())
        puntos = {cid: int(cantidad) for cid, cantidad in filas}
    detalles_por_compra = defaultdict(list)
    if ids:
        for linea in (db.query(models.DetalleCompra)
                      .filter(models.DetalleCompra.compra_id.in_(ids))
                      .order_by(models.DetalleCompra.id).all()):
            detalles_por_compra[linea.compra_id].append(_linea_json(linea))
    # La politica original del dataset sintetico era un punto por cada dolar
    # completo. Solo sirve como estimacion ilustrativa, nunca como auditoria.
    simulacion_puntos_por_dolar = 1
    return {
        "total": total,
        "pagina": pagina,
        "limite": limite,
        "total_paginas": max(1, (total + limite - 1) // limite),
        "registros": [{
            "id": compra.id,
            "fecha": compra.fecha,
            "detalle": compra.detalle,
            "monto_total": round(float(compra.monto_total), 2),
            "puntos_ganados": puntos.get(compra.id),
            "puntos_simulados": (None if compra.id in puntos else int(Decimal(str(compra.monto_total)) * simulacion_puntos_por_dolar)),
            "origen_puntos": "registrados" if compra.id in puntos else "estimacion_sintetica",
            "items": detalles_por_compra.get(compra.id, []),
        } for compra in compras],
    }


@app.get("/clientes/me/movimientos")
def mis_movimientos(
    response: Response,
    pagina: int = Query(1, ge=1),
    limite: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    usuario: models.Usuario = Depends(exigir_cliente),
):
    """Auditoria de puntos propia, sin consultar otros clientes."""
    response.headers["Cache-Control"] = "no-store"
    perfil = _perfil_cliente_autenticado(db, usuario)
    consulta = (db.query(models.MovimientoPunto)
                .filter(models.MovimientoPunto.cliente_id == perfil.id))
    total = consulta.count()
    filas = (consulta.order_by(models.MovimientoPunto.fecha.desc(),
                               models.MovimientoPunto.id.desc())
             .offset((pagina - 1) * limite).limit(limite).all())
    return {
        "total": total,
        "pagina": pagina,
        "total_paginas": max(1, (total + limite - 1) // limite),
        "registros": [{
            "id": mov.id,
            "tipo": mov.tipo,
            "cantidad": int(mov.cantidad or 0),
            "variacion": -(int(mov.cantidad or 0)) if mov.tipo == "canje" else int(mov.cantidad or 0),
            "compra_id": mov.compra_id,
            "fecha": mov.fecha,
        } for mov in filas],
    }


@app.get("/clientes/me/promociones")
def promociones_para_mi(
    response: Response,
    db: Session = Depends(get_db),
    usuario: models.Usuario = Depends(exigir_cliente),
):
    """Catálogo de promociones normales con elegibilidad y próxima emisión."""
    response.headers["Cache-Control"] = "no-store"
    perfil = _perfil_cliente_autenticado(db, usuario)
    promociones = (db.query(models.Promocion)
                   .filter(models.Promocion.activa.is_(True))
                   .order_by(models.Promocion.id.desc()).limit(100).all())
    nivel, _ = nivel_de_cliente(db, perfil.id)
    saldo = int(perfil.puntos_acumulados or 0)
    cupones_activos = cupones_promocion.habilitado(db)
    if cupones_activos:
        reservadas = cupones_promocion.promociones_cumple(db)
        promociones = [p for p in promociones if p.id not in reservadas]
    estados = cupones_promocion.datos_catalogo(db, perfil.id, promociones, hoy_local()) if cupones_activos else {}
    return [{
        **_promocion_respuesta(p),
        **estados.get(p.id, {}),
        "emision_habilitada": cupones_activos,
        "puede_canjear": (promocion_compatible(nivel, p.nivel_minimo) and saldo >= p.costo_puntos
                          and not estados.get(p.id, {}).get("disponible_desde")),
        "cumple_nivel": promocion_compatible(nivel, p.nivel_minimo),
        "faltan_puntos": max(0, p.costo_puntos-saldo),
        "nivel_cliente": nivel,
    } for p in promociones]


@app.get("/clientes/me/cupones")
def mis_cupones(
    response: Response,
    db: Session = Depends(get_db),
    usuario: models.Usuario = Depends(exigir_cliente),
):
    """Cupones propios, incluyendo usados. No expone cupones ajenos."""
    response.headers["Cache-Control"] = "no-store"
    perfil = _perfil_cliente_autenticado(db, usuario)
    filas = (db.query(models.Cupon, models.Promocion)
             .join(models.Promocion, models.Promocion.id == models.Cupon.promocion_id)
             .filter(models.Cupon.cliente_id == perfil.id)
             .order_by(models.Cupon.id.desc()).limit(100).all())
    ids = [cupon.id for cupon, _ in filas]
    codigos = {}
    if ids and cupones_promocion.habilitado(db):
        codigos = {r.cupon_id: r for r in db.query(CodigoCuponPromocion).filter(CodigoCuponPromocion.cupon_id.in_(ids))}
    return [cupones_promocion.foto_cupon(cupon, promo, codigos.get(cupon.id)) for cupon, promo in filas]


app.include_router(crear_router_fidelizacion(get_db, exigir_administrador, exigir_cliente, _perfil_cliente_autenticado))
app.include_router(crear_router_cupones(get_db, exigir_administrador, exigir_cliente, _perfil_cliente_autenticado,
                                       nivel_de_cliente, promocion_compatible))
