"""Reglas y códigos para los cupones adquiridos con puntos."""
from datetime import datetime, time, timedelta, timezone
from secrets import token_hex
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, inspect

import beneficios
from importacion_consumos import QUITO, bloquear_configuracion, hoy_local
from modelos_fidelizacion import (
    CodigoCuponPromocion, ConfiguracionFidelizacion, CuponCumple, ReglaPromocion,
)
from models import Cliente, Cupon, MovimientoPunto, Promocion


class FrecuenciaPromocion(BaseModel):
    frecuencia: Literal["semanal", "mensual"]


class CodigoCupon(BaseModel):
    codigo: str = Field(pattern=r"^(?:[Pp])?[0-9A-Fa-f]{16}$")


def habilitado(db):
    inspeccion = inspect(db.connection())
    return all(inspeccion.has_table(t) for t in ("reglas_promocion", "codigos_cupon_promocion"))


def promociones_cumple(db):
    configuracion = db.get(ConfiguracionFidelizacion, 1)
    reservadas = {p for (p,) in db.query(ReglaPromocion.promocion_id).filter_by(cumpleanios=True)}
    reservadas.update(p for (p,) in db.query(CuponCumple.promocion_id).distinct())
    if configuracion and configuracion.promocion_cumple_id is not None:
        reservadas.add(configuracion.promocion_cumple_id)
    return reservadas


def frecuencia_de(regla):
    return regla.frecuencia if regla is not None else "semanal"


def reservada_para_cumple(db, promocion_id, configuracion, regla):
    return (
        configuracion.promocion_cumple_id == promocion_id
        or (regla is not None and regla.cumpleanios)
        or db.query(CuponCumple.id).filter_by(promocion_id=promocion_id).with_for_update().first() is not None
    )


def guardar_frecuencia(db, promocion_id, frecuencia):
    configuracion = bloquear_configuracion(db)
    if db.get(Promocion, promocion_id) is None:
        raise HTTPException(404, "Promoción no encontrada")
    regla = db.get(ReglaPromocion, promocion_id, with_for_update=True)
    if reservada_para_cumple(db, promocion_id, configuracion, regla):
        raise HTTPException(409, "La promoción de cumpleaños se rige por su campaña anual")
    if regla is None:
        regla = ReglaPromocion(promocion_id=promocion_id, cumpleanios=False)
        db.add(regla)
    regla.frecuencia = frecuencia
    db.commit()
    return {"frecuencia": frecuencia}


def periodo(hoy, frecuencia):
    if frecuencia == "mensual":
        inicio = hoy.replace(day=1)
        siguiente = (inicio.replace(day=28) + timedelta(days=4)).replace(day=1)
    else:
        inicio = hoy - timedelta(days=hoy.weekday())
        siguiente = inicio + timedelta(days=7)
    return a_utc(inicio), a_utc(siguiente), siguiente


def a_utc(dia):
    return datetime.combine(dia, time.min, QUITO).astimezone(timezone.utc).replace(tzinfo=None)


def datos_catalogo(db, cliente_id, promociones, hoy):
    ids = [p.id for p in promociones]
    reglas = {r.promocion_id: r for r in db.query(ReglaPromocion).filter(ReglaPromocion.promocion_id.in_(ids))}
    ultimos = db.query(Cupon.promocion_id, func.max(Cupon.fecha_emision)).filter(
        Cupon.cliente_id == cliente_id, Cupon.promocion_id.in_(ids)
    ).group_by(Cupon.promocion_id)
    disponibles = db.query(Cupon.promocion_id, func.max(Cupon.id)).filter(
        Cupon.cliente_id == cliente_id, Cupon.promocion_id.in_(ids), Cupon.estado == "disponible"
    ).group_by(Cupon.promocion_id)
    limites = dict(ultimos.all())
    pendientes = dict(disponibles.all())
    resultado = {}
    for promocion in promociones:
        frecuencia = frecuencia_de(reglas.get(promocion.id))
        inicio, fin, siguiente = periodo(hoy, frecuencia)
        ultima = limites.get(promocion.id)
        resultado[promocion.id] = {
            "frecuencia": frecuencia,
            "cupon_pendiente_id": pendientes.get(promocion.id),
            "disponible_desde": siguiente.isoformat() if ultima and inicio <= ultima < fin else None,
        }
    return resultado


def foto_cupon(cupon, promocion, registro):
    return {
        "id": cupon.id,
        "promocion": registro.nombre if registro and registro.nombre is not None else promocion.nombre,
        "descripcion": registro.descripcion if registro else promocion.descripcion,
        "costo_puntos": registro.costo_puntos if registro else promocion.costo_puntos,
        "codigo": registro.codigo if registro and cupon.estado == "disponible" else None,
        "estado": cupon.estado,
        "fecha_emision": cupon.fecha_emision,
    }


def emitir(db, cliente_id, promocion_id, nivel_de_cliente, compatible):
    configuracion = bloquear_configuracion(db)
    cliente = db.query(Cliente).filter_by(id=cliente_id).with_for_update().populate_existing().one_or_none()
    if cliente is None or cliente.archivado:
        raise HTTPException(404, "Cliente activo no encontrado")
    promocion = db.query(Promocion).filter_by(id=promocion_id).with_for_update().one_or_none()
    if promocion is None:
        raise HTTPException(404, "Promoción no encontrada")
    regla = db.get(ReglaPromocion, promocion_id, with_for_update=True)
    if reservada_para_cumple(db, promocion_id, configuracion, regla):
        raise HTTPException(409, "Esta promoción se reclama en la campaña de cumpleaños")

    historial = db.query(Cupon).filter_by(cliente_id=cliente_id, promocion_id=promocion_id)
    cupon = historial.filter_by(estado="disponible").order_by(Cupon.id.desc()).with_for_update().first()
    saldo_anterior = int(cliente.puntos_acumulados or 0)
    movimiento = None
    if cupon is None:
        if not promocion.activa:
            raise HTTPException(409, "Esta promoción no está activa")
        frecuencia = frecuencia_de(regla)
        inicio, fin, siguiente = periodo(hoy_local(), frecuencia)
        if historial.filter(Cupon.fecha_emision >= inicio, Cupon.fecha_emision < fin).with_for_update().first():
            raise HTTPException(409, f"Ya obtuviste esta promoción. Disponible desde el {siguiente:%d/%m/%Y}")
        nivel, _ = nivel_de_cliente(db, cliente_id)
        if not compatible(nivel, promocion.nivel_minimo):
            raise HTTPException(409, f"Promoción exclusiva desde nivel {promocion.nivel_minimo}")
        costo = promocion.costo_puntos or 0
        if not 0 < costo <= saldo_anterior:
            raise HTTPException(409, "Puntos insuficientes o costo inválido para este canje")
        cliente.puntos_acumulados = saldo_anterior - costo
        movimiento = MovimientoPunto(cliente_id=cliente_id, cantidad=costo, tipo="canje")
        cupon = Cupon(cliente_id=cliente_id, promocion_id=promocion_id, estado="disponible")
        db.add_all([movimiento, cupon])
        db.flush()

    registro = db.get(CodigoCuponPromocion, cupon.id, with_for_update=True)
    if registro is None:
        registro = CodigoCuponPromocion(
            cupon_id=cupon.id, codigo="P" + token_hex(8).upper(), nombre=promocion.nombre,
            descripcion=promocion.descripcion, costo_puntos=movimiento.cantidad if movimiento else None,
        )
        db.add(registro)
    respuesta = {
        **foto_cupon(cupon, promocion, registro),
        "cliente_id": cliente.id, "cliente": f"{cliente.nombres} {cliente.apellidos}",
        "cupon_id": cupon.id, "cupon_estado": cupon.estado,
        "saldo_anterior": saldo_anterior, "saldo_actual": cliente.puntos_acumulados,
        "movimiento_id": movimiento.id if movimiento else None,
        "emitido": movimiento is not None,
    }
    db.commit()
    return respuesta


def buscar_codigo(db, codigo, bloqueo=False):
    if codigo.startswith("P"):
        consulta = db.query(CodigoCuponPromocion, Cupon, Promocion, Cliente).join(
            Cupon, Cupon.id == CodigoCuponPromocion.cupon_id
        ).join(Promocion, Promocion.id == Cupon.promocion_id).join(
            Cliente, Cliente.id == Cupon.cliente_id
        ).filter(CodigoCuponPromocion.codigo == codigo)
        encontrado = (consulta.with_for_update() if bloqueo else consulta).one_or_none()
        if encontrado is not None:
            registro, cupon, promocion, cliente = encontrado
            return registro, cupon, cliente, foto_cupon(cupon, promocion, registro)
    else:
        consulta = db.query(CuponCumple, Cliente).join(Cliente, Cliente.id == CuponCumple.cliente_id).filter(
            CuponCumple.codigo == codigo
        )
        encontrado = (consulta.with_for_update() if bloqueo else consulta).one_or_none()
        if encontrado is not None:
            cupon, cliente = encontrado
            datos = beneficios.datos_cupon(cupon, hoy_local())
            datos["promocion"] = datos["nombre"]
            return None, cupon, cliente, datos
    raise HTTPException(404, "Cupón no encontrado")


def validar(db, codigo, admin_id=None):
    codigo = codigo.upper()
    if admin_id is not None:
        bloquear_configuracion(db)
    registro, cupon, cliente, datos = buscar_codigo(db, codigo, bloqueo=admin_id is not None)
    if cliente.archivado:
        raise HTTPException(409, "La cuenta del titular está archivada")
    if admin_id is not None:
        if datos["estado"] != "disponible":
            raise HTTPException(409, "El cupón ya se usó o está fuera de vigencia")
        if registro is not None:
            cupon.estado = "canjeado"
            registro.canjeado_en = datetime.now(timezone.utc).replace(tzinfo=None)
            registro.canjeado_por_id = admin_id
        else:
            cupon.canjeado = True
            cupon.canjeado_por_id = admin_id
        datos["estado"] = "canjeado"
        datos["codigo"] = None
    respuesta = {
        **datos,
        "tipo": "promocion" if registro is not None else "cumpleanios",
        "cliente": f"{cliente.nombres} {cliente.apellidos}",
        "cedula_terminacion": cliente.cedula[-4:],
    }
    if admin_id is not None:
        db.commit()
    return respuesta
