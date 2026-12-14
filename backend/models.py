from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Boolean, Numeric, text
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base

class Usuario(Base):
    __tablename__ = "usuarios"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True)
    hashed_password = Column(String(255))
    rol = Column(String(20), default="cliente")
    # Los usuarios existentes permanecen activos tras la migracion.
    activo = Column(Boolean, nullable=False, default=True, server_default=text("1"))
    token_activacion_hash = Column(String(64), nullable=True, index=True)
    token_activacion_expira = Column(DateTime, nullable=True)
    # Restablecimiento mediante correo: solo guardamos el hash del token.
    token_reset_hash = Column(String(64), nullable=True, index=True)
    token_reset_expira = Column(DateTime, nullable=True)

class Parametro(Base):
    __tablename__ = "parametros"
    id = Column(Integer, primary_key=True, index=True)
    puntos_por_dolar = Column(Integer, default=1)
    umbral_riesgo_alto = Column(Float, default=0.7)

class Cliente(Base):
    __tablename__ = "clientes"
    id = Column(Integer, primary_key=True, index=True)
    nombres = Column(String(100))
    apellidos = Column(String(100))
    cedula = Column(String(10), unique=True, index=True)
    telefono = Column(String(15))
    correo = Column(String(254), nullable=True, index=True)
    correo_verificado = Column(Boolean, nullable=False, default=False, server_default=text("0"))
    correo_pendiente = Column(String(254), nullable=True)
    correo_verificacion_hash = Column(String(64), nullable=True, index=True)
    correo_verificacion_expira = Column(DateTime, nullable=True)
    archivado = Column(Boolean, nullable=False, default=False, server_default=text("0"))
    archivado_en = Column(DateTime, nullable=True)
    puntos_acumulados = Column(Integer, default=0)
    nombre_usuario = Column(String(30), unique=True, nullable=True, index=True)
    
    # Relaciones (Un cliente tiene muchas compras, movimientos, cupones y predicciones)
    compras = relationship("Compra", back_populates="cliente")
    movimientos = relationship("MovimientoPunto", back_populates="cliente")
    cupones = relationship("Cupon", back_populates="cliente")
    predicciones = relationship("Prediccion", back_populates="cliente")

class Compra(Base):
    __tablename__ = "compras"
    id = Column(Integer, primary_key=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"))
    monto_total = Column(Float)
    detalle = Column(String(255), nullable=False)  # Obligatorio en nuevas bases de prueba
    fecha = Column(DateTime, default=datetime.utcnow)
    
    cliente = relationship("Cliente", back_populates="compras")
    movimientos = relationship("MovimientoPunto", back_populates="compra")
    lineas = relationship("DetalleCompra", back_populates="compra")

class MovimientoPunto(Base):
    __tablename__ = "movimientos_puntos"
    id = Column(Integer, primary_key=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"))
    # NULL para movimientos historicos sin vinculacion comprobada o canjes independientes.
    compra_id = Column(Integer, ForeignKey("compras.id"), nullable=True, index=True)
    cantidad = Column(Integer)
    tipo = Column(String(20)) # Puede ser "acumulacion" o "canje"
    fecha = Column(DateTime, default=datetime.utcnow)
    
    cliente = relationship("Cliente", back_populates="movimientos")
    compra = relationship("Compra", back_populates="movimientos")

class Promocion(Base):
    __tablename__ = "promociones"
    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(100))
    descripcion = Column(String(255))
    costo_puntos = Column(Integer)
    activa = Column(Boolean, default=True)
    # M08: las promociones antiguas quedan disponibles desde nivel Basico.
    nivel_minimo = Column(String(20), nullable=False, default="Basico", server_default=text("'Basico'"))

class Cupon(Base):
    __tablename__ = "cupones"
    id = Column(Integer, primary_key=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"))
    promocion_id = Column(Integer, ForeignKey("promociones.id"))
    estado = Column(String(20), default="disponible") # "disponible", "canjeado", "expirado"
    fecha_emision = Column(DateTime, default=datetime.utcnow)
    
    cliente = relationship("Cliente", back_populates="cupones")
    promocion = relationship("Promocion")

class Prediccion(Base):
    __tablename__ = "predicciones"
    id = Column(Integer, primary_key=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"))
    riesgo_abandono = Column(Float) # Porcentaje del modelo ML
    nivel_riesgo = Column(String(20)) # "Alto", "Medio", "Bajo"
    fecha = Column(DateTime, default=datetime.utcnow)
    
    cliente = relationship("Cliente", back_populates="predicciones")

# M07: catalogo de productos para POS. No reemplaza ni migra compras historicas.
class Producto(Base):
    __tablename__ = "productos"
    id = Column(Integer, primary_key=True, index=True)
    codigo = Column(String(30), unique=True, nullable=False, index=True)
    nombre = Column(String(100), nullable=False)
    categoria = Column(String(60), nullable=False)
    descripcion = Column(String(255), nullable=False, default="")
    precio = Column(Numeric(10, 2), nullable=False)
    tipo_producto = Column(String(20), nullable=False, default="Comida", server_default=text("'Comida'"))
    presentacion = Column(String(80), nullable=False, default="", server_default=text("''"))
    alergenos = Column(String(255), nullable=False, default="", server_default=text("''"))
    tiempo_preparacion_min = Column(Integer, nullable=False, default=0, server_default=text("0"))
    activo = Column(Boolean, nullable=False, default=True, server_default=text("1"))
    lineas = relationship("DetalleCompra", back_populates="producto")


class DetalleCompra(Base):
    __tablename__ = "detalles_compra"
    id = Column(Integer, primary_key=True)
    compra_id = Column(Integer, ForeignKey("compras.id"), nullable=False, index=True)
    producto_id = Column(Integer, ForeignKey("productos.id"), nullable=False, index=True)
    codigo_producto = Column(String(30), nullable=False)
    nombre_producto = Column(String(100), nullable=False)
    categoria_producto = Column(String(60), nullable=False)
    cantidad = Column(Integer, nullable=False)
    precio_unitario = Column(Numeric(10, 2), nullable=False)
    subtotal = Column(Numeric(10, 2), nullable=False)

    compra = relationship("Compra", back_populates="lineas")
    producto = relationship("Producto", back_populates="lineas")
