"""Comprobar SMTP con tu propio correo. NO modifica MySQL."""
from pathlib import Path
import sys
import os
from dotenv import load_dotenv
ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')
sys.path.insert(0, str(ROOT / 'backend'))
import invitaciones

if __name__ == '__main__':
    destino = os.getenv('SMTP_TEST_TO', '').strip()
    if not destino:
        raise SystemExit('Define SMTP_TEST_TO=tu_correo_de_prueba en .env; no lo compartas aquí')
    if os.getenv('IGUANATU_EMAIL_MODE', '').lower() != 'smtp':
        raise SystemExit('Para envío real, configura IGUANATU_EMAIL_MODE=smtp en .env')
    if invitaciones.direccion_ficticia(destino):
        raise SystemExit('SMTP_TEST_TO debe ser un correo real que controles')
    correcto = invitaciones.enviar_correo_prueba(destino)
    print('ACEPTADO POR SERVIDOR SMTP (revisa bandeja/spam)' if correcto else
          'ENVIO NO CONFIRMADO: revisa credenciales, remitente, estado SMTP y log de Brevo')
