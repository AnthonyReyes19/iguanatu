"""Correos transaccionales IguanaTu. No envía contraseñas; no expone tokens en APIs.

Se carga .env desde database.py/security.py antes de usar este módulo.
"""
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import quote


def direccion_ficticia(correo):
    """No enviar a dominios reservados de demostración. Nunca inventar destinatarios."""
    if not correo or "@" not in correo:
        return True
    dominio = correo.strip().lower().rsplit("@", 1)[-1]
    return (dominio in {"example.com", "example.org", "example.net", "localhost"}
            or dominio.endswith((".invalid", ".test", ".example", ".localhost")))


def _url_para(accion, token):
    base = os.getenv("IGUANATU_PWA_PUBLIC_URL", "http://localhost:5174").rstrip("/")
    if os.getenv("IGUANATU_APP_ENV", "development").lower() == "production" and not base.startswith("https://"):
        raise ValueError("En producción la PWA debe tener HTTPS público")
    return f"{base}/#{accion}={quote(token, safe='')}"


def _enviar(destinatario, asunto, texto):
    if direccion_ficticia(destinatario):
        return False
    modo = os.getenv("IGUANATU_EMAIL_MODE", "disabled").strip().lower()
    print("[DEBUG SMTP] MODO:", modo)
    print("[DEBUG SMTP] HOST:", os.getenv("SMTP_HOST"))
    print("[DEBUG SMTP] USER CONFIGURADO:", bool(os.getenv("SMTP_USER")))
    print("[DEBUG SMTP] PASSWORD CONFIGURADA:", bool(os.getenv("SMTP_PASSWORD")))
    print("[DEBUG SMTP] FROM:", os.getenv("SMTP_FROM"))
    if modo == "console":
        if os.getenv("IGUANATU_APP_ENV", "development").lower() != "development":
            return False
        print(f"[PRUEBA LOCAL: NO ENVIADO] Para: {destinatario} | Asunto: {asunto}\n{texto}")
        return True
    if modo != "smtp":
        return False
    host = os.getenv("SMTP_HOST", "").strip()
    sender = os.getenv("SMTP_FROM", "").strip()
    user = os.getenv("SMTP_USER", "").strip()
    passwd = os.getenv("SMTP_PASSWORD", "")
    if not all((host, sender, user, passwd)):
        return False
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = destinatario
    msg["Subject"] = asunto
    msg.set_content(texto)
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        if os.getenv("SMTP_SSL", "0") == "1":
            with smtplib.SMTP_SSL(host, port, timeout=20, context=ssl.create_default_context()) as conn:
                conn.login(user, passwd)
                conn.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as conn:
                conn.ehlo()
                conn.starttls(context=ssl.create_default_context())
                conn.ehlo()
                conn.login(user, passwd)
                conn.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError, ValueError) as exc:
        # No mostrar credenciales ni enlaces de recuperación en producción.
        print("[SMTP] Envío fallido:", type(exc).__name__)
        return False


def enviar_invitacion(destinatario, nombre, cedula, token):
    if not token or direccion_ficticia(destinatario):
        return False
    texto = (f"Hola {nombre},\n\n¡Bienvenido al programa de puntos de IguanaTu!\n"
             f"Tu usuario es tu cédula: {cedula}.\n"
             "Crea tu contraseña personal desde este enlace (24 horas, un solo uso):\n"
             f"{_url_para('activar', token)}\n\n"
             "Nunca compartas este enlace. Si no solicitaste el registro, comunícate con IguanaTu.\n")
    return _enviar(destinatario, "Bienvenido a IguanaTu | Activa tu cuenta", texto)


def enviar_verificacion_correo(destinatario, nombre, token):
    if direccion_ficticia(destinatario):
        return False
    texto = (f"Hola {nombre},\n\n"
             "Se solicitó cambiar el correo de tu cuenta IguanaTu a esta dirección.\n"
             "Confirma que es tuya con este enlace (válido 24 horas):\n"
             f"{_url_para('verificar-correo', token)}\n\n"
             "Si no solicitaste el cambio, ignora este mensaje y avisa al restaurante.\n")
    return _enviar(destinatario, "IguanaTu | Verifica tu nuevo correo", texto)


def enviar_restablecimiento(destinatario, nombre, cedula, token):
    if direccion_ficticia(destinatario):
        return False
    texto = (f"Hola {nombre},\n\nSe solicitó recuperar el acceso a IguanaTu.\n"
             f"Usuario: {cedula}\n"
             "Crea una contraseña nueva desde este enlace (30 minutos, un solo uso):\n"
             f"{_url_para('recuperar', token)}\n\n"
             "Si no lo solicitaste, ignora este correo; tu contraseña no se ha cambiado.\n")
    return _enviar(destinatario, "IguanaTu | Restablece tu contraseña", texto)


def notificar_cambio_correo(destinatario, nombre):
    if direccion_ficticia(destinatario):
        return False
    texto = (f"Hola {nombre},\n\nSe confirmó un cambio del correo asociado a tu cuenta IguanaTu. "
             "Si no autorizaste este cambio, contacta al restaurante de inmediato.\n")
    return _enviar(destinatario, "IguanaTu | Aviso de cambio de correo", texto)


def enviar_correo_prueba(destinatario):
    """Mensaje sin credenciales ni tokens, para validar Brevo sin tocar MySQL."""
    return _enviar(destinatario, "IguanaTu | Prueba de configuración SMTP",
                   "Esta es una prueba de envío SMTP de IguanaTu. No incluye datos de clientes.\n")
