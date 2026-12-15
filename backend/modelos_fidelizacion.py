from sqlalchemy import (Boolean, Column, Date, DateTime, ForeignKey, Integer, JSON,
                        Numeric, String, UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase

from models import Cliente, Cupon, MovimientoPunto, Promocion, Usuario


class BaseFidelizacion(DeclarativeBase):
    pass


class PerfilFidelizacion(BaseFidelizacion):
    __tablename__ = "m09_perfiles"
    __table_args__ = {"mysql_engine": "InnoDB"}

    cliente_id = Column(Integer, ForeignKey(Cliente.id), primary_key=True, autoincrement=False)
    ruc = Column(String(13), unique=True)
    cumple_mes = Column(Integer)
    cumple_dia = Column(Integer)


class CorreccionCumpleanios(BaseFidelizacion):
    __tablename__ = "correcciones_cumpleanios"
    __table_args__ = {"mysql_engine": "InnoDB"}

    id = Column(Integer, primary_key=True)
    cliente_id = Column(Integer, ForeignKey(Cliente.id), nullable=False)
    administrador_id = Column(Integer, ForeignKey(Usuario.id), nullable=False)
    mes_anterior = Column(Integer)
    dia_anterior = Column(Integer)
    mes = Column(Integer, nullable=False)
    dia = Column(Integer, nullable=False)
    motivo = Column(String(255), nullable=False)
    fecha = Column(DateTime, nullable=False)


class ConfiguracionFidelizacion(BaseFidelizacion):
    __tablename__ = "m09_configuracion"
    __table_args__ = {"mysql_engine": "InnoDB"}

    id = Column(Integer, primary_key=True, autoincrement=False)
    promocion_cumple_id = Column(Integer, ForeignKey(Promocion.id))


class LoteConsumo(BaseFidelizacion):
    __tablename__ = "m09_lotes"
    __table_args__ = (UniqueConstraint("mes", "corte", name="uq_m09_mes_corte"), {"mysql_engine": "InnoDB"})

    id = Column(Integer, primary_key=True)
    mes = Column(Date, nullable=False)
    corte = Column(Date, nullable=False)
    huella = Column(String(64), nullable=False)
    administrador_id = Column(Integer, ForeignKey(Usuario.id), nullable=False)
    fecha = Column(DateTime, nullable=False)
    tarifa = Column(Integer, nullable=False)
    total_reporte = Column(Numeric(16, 2), nullable=False)
    resumen = Column(JSON, nullable=False)


class ConsumoPeriodo(BaseFidelizacion):
    __tablename__ = "m09_consumos"
    __table_args__ = (
        UniqueConstraint("cliente_id", "mes", name="uq_m09_cliente_mes"),
        UniqueConstraint("mes", "documento_huella", name="uq_m09_documento_mes"),
        {"mysql_engine": "InnoDB"},
    )

    id = Column(Integer, primary_key=True)
    cliente_id = Column(Integer, ForeignKey(Cliente.id), nullable=False)
    mes = Column(Date, nullable=False)
    corte = Column(Date, nullable=False)
    documento_huella = Column(String(64), nullable=False)
    monto = Column(Numeric(12, 2), nullable=False)
    cantidad = Column(Integer)
    puntos = Column(Integer, nullable=False)


class AcreditacionPeriodo(BaseFidelizacion):
    __tablename__ = "m09_acreditaciones"
    __table_args__ = (UniqueConstraint("lote_id", "consumo_id", name="uq_m09_lote_consumo"), {"mysql_engine": "InnoDB"})

    id = Column(Integer, primary_key=True)
    lote_id = Column(Integer, ForeignKey(LoteConsumo.id), nullable=False)
    consumo_id = Column(Integer, ForeignKey(ConsumoPeriodo.id), nullable=False)
    movimiento_id = Column(Integer, ForeignKey(MovimientoPunto.id), unique=True)
    administrador_id = Column(Integer, ForeignKey(Usuario.id), nullable=False)
    fecha = Column(DateTime, nullable=False)
    monto = Column(Numeric(12, 2), nullable=False)
    puntos_incrementales = Column(Integer, nullable=False)


class CuponCumple(BaseFidelizacion):
    __tablename__ = "m09_cupones_cumple"
    __table_args__ = (UniqueConstraint("cliente_id", "anio", name="uq_m09_cumple_anual"), {"mysql_engine": "InnoDB"})

    id = Column(Integer, primary_key=True)
    cliente_id = Column(Integer, ForeignKey(Cliente.id), nullable=False)
    promocion_id = Column(Integer, ForeignKey(Promocion.id), nullable=False)
    anio = Column(Integer, nullable=False)
    valido_el = Column(Date, nullable=False)
    codigo = Column(String(16), nullable=False, unique=True)
    nombre = Column(String(100), nullable=False)
    descripcion = Column(String(255))
    canjeado = Column(Boolean, nullable=False, default=False)
    canjeado_por_id = Column(Integer, ForeignKey(Usuario.id))


class ReglaPromocion(BaseFidelizacion):
    __tablename__ = "reglas_promocion"
    __table_args__ = {"mysql_engine": "InnoDB"}

    promocion_id = Column(Integer, ForeignKey(Promocion.id), primary_key=True, autoincrement=False)
    frecuencia = Column(String(8), nullable=False, default="semanal")
    cumpleanios = Column(Boolean, nullable=False, default=False)


class CodigoCuponPromocion(BaseFidelizacion):
    __tablename__ = "codigos_cupon_promocion"
    __table_args__ = {"mysql_engine": "InnoDB"}

    cupon_id = Column(Integer, ForeignKey(Cupon.id), primary_key=True, autoincrement=False)
    codigo = Column(String(17), nullable=False, unique=True)
    nombre = Column(String(100))
    descripcion = Column(String(255))
    costo_puntos = Column(Integer)
    canjeado_en = Column(DateTime)
    canjeado_por_id = Column(Integer, ForeignKey(Usuario.id))
