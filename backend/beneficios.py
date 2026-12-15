"""Vinculación RUC y campaña de cumpleaños."""
from datetime import date, datetime, timezone
from secrets import token_hex

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import inspect

from models import Cliente, Parametro, Promocion
from modelos_fidelizacion import (
    ConfiguracionFidelizacion, CorreccionCumpleanios, CuponCumple, PerfilFidelizacion, ReglaPromocion,
)
from importacion_consumos import bloquear_configuracion, hoy_local


class VinculoRuc(BaseModel):
    cedula: str = Field(pattern=r"^[0-9]{10}$")
    ruc: str = Field(pattern=r"^[0-9]{13}$")
    identidad_verificada: bool


class CampanaCumple(BaseModel):
    promocion_id: int | None = Field(default=None, gt=0)


class PremioCumple(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    nombre: str = Field(min_length=3, max_length=100)
    descripcion: str = Field(min_length=3, max_length=255)


class FechaCumple(BaseModel):
    mes: int = Field(ge=1, le=12)
    dia: int = Field(ge=1, le=31)


class CorregirFechaCumple(FechaCumple):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    mes_anterior: int | None = Field(ge=1, le=12)
    dia_anterior: int | None = Field(ge=1, le=31)
    motivo: str = Field(min_length=5, max_length=255)


class CodigoCumple(BaseModel):
    codigo: str = Field(pattern=r"^[A-Fa-f0-9]{16}$")


class TarifaPuntos(BaseModel):
    puntos_por_dolar: int = Field(ge=1, le=2_147_483_647)


def tarifa_puntos(db, nueva=None):
    consulta = db.query(Parametro).order_by(Parametro.id)
    if nueva is None:
        parametro = consulta.first()
        return {"puntos_por_dolar": parametro.puntos_por_dolar if parametro else None}
    bloquear_configuracion(db)
    parametro = consulta.with_for_update().first()
    if parametro is None:
        parametro = Parametro()
        db.add(parametro)
    parametro.puntos_por_dolar = nueva.puntos_por_dolar
    db.commit()
    return {"puntos_por_dolar": nueva.puntos_por_dolar}


def perfil_para_editar(db, cliente_id):
    cliente = db.query(Cliente).filter_by(id=cliente_id).with_for_update().populate_existing().one_or_none()
    if not cliente or cliente.archivado:
        raise HTTPException(404, "Cliente activo no encontrado")
    perfil = db.query(PerfilFidelizacion).filter_by(cliente_id=cliente_id).with_for_update().one_or_none()
    if perfil is None:
        perfil = PerfilFidelizacion(cliente_id=cliente_id)
        db.add(perfil)
    return perfil


def vincular_ruc(db, datos):
    if not datos.identidad_verificada or datos.ruc in {"9" * 13, "0" * 13}:
        raise HTTPException(422, "Indica un RUC de cliente y confirma que verificaste su titularidad")
    bloquear_configuracion(db)
    cliente = db.query(Cliente.id).filter_by(cedula=datos.cedula, archivado=False).with_for_update().first()
    if cliente is None:
        raise HTTPException(404, "Cliente activo no encontrado")
    otro = db.query(PerfilFidelizacion).filter_by(ruc=datos.ruc).with_for_update().first()
    if otro and otro.cliente_id != cliente.id:
        raise HTTPException(409, "El RUC ya está vinculado a otra cuenta")
    perfil = perfil_para_editar(db, cliente.id)
    if perfil.ruc and perfil.ruc != datos.ruc:
        raise HTTPException(409, "El cliente ya tiene un RUC vinculado. Revisa su historial antes de cambiarlo")
    perfil.ruc = datos.ruc
    db.commit()
    return {"mensaje": "RUC vinculado al cliente"}


def configurar_campana(db, datos):
    configuracion = bloquear_configuracion(db)
    if datos.promocion_id is not None:
        promocion = db.query(Promocion).filter_by(id=datos.promocion_id, activa=True).with_for_update().first()
        if promocion is None:
            raise HTTPException(422, "Selecciona una promoción activa")
    if inspect(db.connection()).has_table("reglas_promocion"):
        promociones = {configuracion.promocion_cumple_id, datos.promocion_id} - {None}
        for promocion_id in promociones:
            regla = db.get(ReglaPromocion, promocion_id)
            if regla is None:
                db.add(ReglaPromocion(promocion_id=promocion_id, cumpleanios=True))
            else:
                regla.cumpleanios = True
    configuracion.promocion_cumple_id = datos.promocion_id
    db.commit()
    return {"promocion_id": datos.promocion_id}


def resumen_premio_cumple(promocion):
    return {"id": promocion.id, "nombre": promocion.nombre, "activa": promocion.activa, "costo_puntos": 0}


def crear_premio_cumple(db, datos):
    bloquear_configuracion(db)
    promocion = Promocion(nombre=datos.nombre, descripcion=datos.descripcion,
                          costo_puntos=0, nivel_minimo="Basico", activa=True)
    db.add(promocion)
    db.flush()
    db.add(ReglaPromocion(promocion_id=promocion.id, cumpleanios=True))
    resultado = resumen_premio_cumple(promocion)
    db.commit()
    return resultado


def validar_fecha_cumple(datos):
    try:
        date(2000, datos.mes, datos.dia)
    except ValueError as exc:
        raise HTTPException(422, "El día no corresponde al mes seleccionado") from exc


def guardar_cumple(db, cliente, datos):
    validar_fecha_cumple(datos)
    perfil = perfil_para_editar(db, cliente.id)
    # Los cambios se realizan por soporte después de confirmar la información con el titular.
    if perfil.cumple_mes and (perfil.cumple_mes, perfil.cumple_dia) != (datos.mes, datos.dia):
        raise HTTPException(409, "Solicita al restaurante que revise la fecha ya registrada")
    perfil.cumple_mes = datos.mes
    perfil.cumple_dia = datos.dia
    db.commit()
    return {"mes": datos.mes, "dia": datos.dia}


def cliente_activo_por_cedula(db, cedula):
    cliente = db.query(Cliente).filter_by(cedula=cedula, archivado=False).one_or_none()
    if cliente is None:
        raise HTTPException(404, "Cliente activo no encontrado")
    return cliente


def consultar_cumple_en_mostrador(db, cliente):
    resultado = consultar_cumple(db, cliente)
    if resultado["cupon"] is not None:
        resultado["cupon"].pop("codigo", None)
    return {"cliente": f"{cliente.nombres} {cliente.apellidos}".strip(), **resultado}


def corregir_cumple(db, cliente, datos, administrador_id):
    validar_fecha_cumple(datos)
    if not inspect(db.connection()).has_table(CorreccionCumpleanios.__tablename__):
        raise HTTPException(503, "Prepara la tabla de correcciones de cumpleaños en MySQL")
    bloquear_configuracion(db)
    perfil = perfil_para_editar(db, cliente.id)
    anterior = (perfil.cumple_mes, perfil.cumple_dia)
    nueva = (datos.mes, datos.dia)
    if anterior == nueva:
        return {"cambio": False, **consultar_cumple_en_mostrador(db, cliente)}
    if anterior != (datos.mes_anterior, datos.dia_anterior):
        raise HTTPException(409, "La fecha cambió. Vuelve a consultar al cliente antes de corregirla.")
    db.add(CorreccionCumpleanios(
        cliente_id=cliente.id, administrador_id=administrador_id,
        mes_anterior=anterior[0], dia_anterior=anterior[1], mes=datos.mes, dia=datos.dia,
        motivo=datos.motivo, fecha=datetime.now(timezone.utc).replace(tzinfo=None),
    ))
    perfil.cumple_mes, perfil.cumple_dia = nueva
    db.commit()
    return {"cambio": True, **consultar_cumple_en_mostrador(db, cliente)}


def datos_cupon(cupon, hoy):
    if cupon is None:
        return None
    estado = "canjeado" if cupon.canjeado else "disponible" if cupon.valido_el == hoy else "vencido"
    return {"nombre": cupon.nombre, "descripcion": cupon.descripcion, "valido_el": cupon.valido_el, "costo_puntos": 0,
            "codigo": cupon.codigo if estado == "disponible" else None, "estado": estado}


def consultar_cumple(db, cliente):
    hoy = hoy_local()
    perfil = db.get(PerfilFidelizacion, cliente.id)
    configuracion = db.get(ConfiguracionFidelizacion, 1)
    promocion = db.get(Promocion, configuracion.promocion_cumple_id) if configuracion and configuracion.promocion_cumple_id else None
    cupon = db.query(CuponCumple).filter_by(cliente_id=cliente.id, anio=hoy.year).first()
    aniversario = (perfil.cumple_mes, perfil.cumple_dia) if perfil else (None, None)
    return {"mes": aniversario[0], "dia": aniversario[1],
            "puede_reclamar": bool(not cupon and promocion and promocion.activa
                                   and aniversario == (hoy.month, hoy.day)),
            "promocion": promocion.nombre if promocion and promocion.activa else None,
            "cupon": datos_cupon(cupon, hoy)}


def emitir_cupon(db, cliente):
    hoy = hoy_local()
    configuracion = bloquear_configuracion(db)
    perfil = perfil_para_editar(db, cliente.id)
    cupon = db.query(CuponCumple).filter_by(cliente_id=cliente.id, anio=hoy.year).with_for_update().first()
    if cupon:
        return datos_cupon(cupon, hoy)
    if (perfil.cumple_mes, perfil.cumple_dia) != (hoy.month, hoy.day):
        raise HTTPException(409, "El cupón se puede reclamar durante tu cumpleaños")
    promocion = db.query(Promocion).filter_by(id=configuracion.promocion_cumple_id,
                                             activa=True).with_for_update().first()
    if not promocion:
        raise HTTPException(409, "La campaña de cumpleaños no está activa")
    cupon = CuponCumple(cliente_id=cliente.id, promocion_id=promocion.id, anio=hoy.year,
                       valido_el=hoy, codigo=token_hex(8).upper(), nombre=promocion.nombre,
                       descripcion=promocion.descripcion)
    db.add(cupon)
    db.commit()
    return datos_cupon(cupon, hoy)


def canjear_cumple(db, datos, admin_id):
    hoy = hoy_local()
    bloquear_configuracion(db)
    cupon = db.query(CuponCumple).filter_by(codigo=datos.codigo.upper()).with_for_update().first()
    if cupon is None:
        raise HTTPException(404, "Cupón de cumpleaños no encontrado")
    if cupon.canjeado or cupon.valido_el != hoy:
        raise HTTPException(409, "El cupón ya se usó o está fuera de vigencia")
    cliente = db.query(Cliente).filter_by(id=cupon.cliente_id, archivado=False).with_for_update().first()
    if cliente is None:
        raise HTTPException(409, "La cuenta del titular no está activa")
    cupon.canjeado = True
    cupon.canjeado_por_id = admin_id
    db.commit()
    return datos_cupon(cupon, hoy)
