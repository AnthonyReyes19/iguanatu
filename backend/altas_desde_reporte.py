"""Altas de fidelización aprobadas dentro de la confirmación del reporte."""
import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_

import invitaciones
from lector_reporte_consumo import MAX_FILAS, etiqueta
from modelos_fidelizacion import PerfilFidelizacion
from models import Cliente, Usuario
from schemas import ClienteBase, cedula_09_valida
from security import get_password_hash

logger = logging.getLogger(__name__)


class AltaAutorizada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fila: int = Field(ge=1, le=MAX_FILAS)
    huella: str = Field(pattern=r"^[0-9a-f]{64}$")
    invitar: bool = False


@dataclass(frozen=True)
class Candidato:
    cedula: str
    nombres: str
    ruc: str | None
    correo: str | None
    fila_cedula: int
    huella: str

    def vista(self):
        return {
            "cedula_terminacion": self.cedula[-4:],
            "fila_cedula": self.fila_cedula,
            "permite_invitacion": self.correo is not None,
            "huella": self.huella,
        }


def correo_utilizable(valor):
    try:
        correo = ClienteBase.validar_correo(valor) if len(valor) <= 254 else None
    except ValueError:
        return None
    return correo if correo and not invitaciones.direccion_ficticia(correo) else None


def candidatos_del_reporte(ventas, documentos, admisibles, firma, firmar):
    por_documento = {v.documento: v for v in ventas if v.formato_ok and not v.consumidor_final}
    candidatos = {}
    for venta in admisibles:
        tipo, numero = venta.documento
        fila_cedula = venta
        ruc = None
        if tipo == "RUC" and numero.endswith("001"):
            ruc = numero
            numero = numero[:10]
            clave = ("CED", numero)
            fila_cedula = por_documento.get(clave)
            if (fila_cedula is None or documentos[clave] != 1
                    or fila_cedula.total != 0 or (fila_cedula.cantidad or 0) != 0
                    or etiqueta(fila_cedula.razon_social) != etiqueta(venta.razon_social)):
                continue
        elif tipo != "CED":
            continue
        if not cedula_09_valida(numero) or not 0 < len(venta.razon_social) <= 100:
            continue
        correos = {correo_utilizable(venta.correo), correo_utilizable(fila_cedula.correo)} - {None}
        correo = next(iter(correos)) if len(correos) == 1 else None
        huella = firmar([firma, venta.fila, venta.documento, venta.razon_social, venta.correo,
                        fila_cedula.fila, fila_cedula.razon_social, fila_cedula.correo])
        candidatos[venta.fila] = Candidato(numero, venta.razon_social, ruc, correo, fila_cedula.fila, huella)
    return candidatos


def registrar_altas(db, selecciones, candidatos):
    creados = 0
    vinculados = 0
    envios = []
    for alta in sorted(selecciones, key=lambda item: item.fila):
        candidato = candidatos.get(alta.fila)
        if candidato is None or candidato.huella != alta.huella:
            raise HTTPException(409, f"Fila {alta.fila}: revisa otra vez el archivo y la identidad del titular")
        if alta.invitar and candidato.correo is None:
            raise HTTPException(409, f"Fila {alta.fila}: el reporte no contiene un correo válido y único para el titular")
        cliente = db.query(Cliente).filter_by(cedula=candidato.cedula).with_for_update().one_or_none()
        if cliente is not None and cliente.archivado:
            raise HTTPException(409, f"Fila {alta.fila}: el perfil está archivado")
        if cliente is None:
            usuario = db.query(Usuario.id).filter_by(username=candidato.cedula).with_for_update().one_or_none()
            if usuario is not None:
                raise HTTPException(409, f"Fila {alta.fila}: existe un usuario sin perfil para esa cédula")
            correo = candidato.correo if alta.invitar else None
            if correo:
                ocupado = db.query(Cliente.id).filter(or_(
                    func.lower(Cliente.correo) == correo, func.lower(Cliente.correo_pendiente) == correo,
                )).with_for_update().first()
                if ocupado:
                    raise HTTPException(409, f"Fila {alta.fila}: el correo ya está asociado a otro perfil")
            cliente = Cliente(cedula=candidato.cedula, nombres=candidato.nombres, apellidos="",
                              correo=correo, puntos_acumulados=0)
            cuenta = Usuario(username=candidato.cedula, rol="cliente", activo=False,
                             hashed_password=get_password_hash(secrets.token_urlsafe(32)))
            if correo:
                token = secrets.token_urlsafe(32)
                cuenta.token_activacion_hash = hashlib.sha256(token.encode()).hexdigest()
                cuenta.token_activacion_expira = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=24)
                envios.append((correo, cliente.nombres, candidato.cedula, token))
            db.add_all([cliente, cuenta])
            db.flush()
            creados += 1
        if candidato.ruc:
            titular = db.query(PerfilFidelizacion).filter_by(ruc=candidato.ruc).with_for_update().one_or_none()
            if titular is not None and titular.cliente_id != cliente.id:
                raise HTTPException(409, f"Fila {alta.fila}: el RUC está vinculado a otra cuenta")
            perfil = db.get(PerfilFidelizacion, cliente.id, with_for_update=True)
            if perfil is not None and perfil.ruc and perfil.ruc != candidato.ruc:
                raise HTTPException(409, f"Fila {alta.fila}: el cliente ya tiene otro RUC")
            if titular is None:
                if perfil is None:
                    perfil = PerfilFidelizacion(cliente_id=cliente.id)
                    db.add(perfil)
                perfil.ruc = candidato.ruc
                db.flush()
                vinculados += 1
    return creados, vinculados, envios


def enviar_invitacion_pendiente(*datos):
    try:
        invitaciones.enviar_invitacion(*datos)
    except (ValueError, OSError):
        logger.warning("No se pudo enviar una invitación de alta desde el reporte")
