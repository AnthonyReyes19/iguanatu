from pydantic import BaseModel, Field, ConfigDict, field_validator, AfterValidator, AliasChoices
from typing import Annotated, Literal
from decimal import Decimal
import re

# Política única para alta, activación, recuperación y cambio de contraseña.
# Longitud: entre 8 y 64 caracteres; se admiten letras, números y símbolos.
# No exigimos una combinación arbitraria de tipos de caracteres, pero bloqueamos
# contraseñas obviamente comprometidas. La cédula se bloquea en main.py.
CLAVES_COMUNES = {"12345678", "123456789", "1234567890", "password123", "password", "contrasena123", "contraseña123", "qwerty123"}


def validar_clave_nueva(valor: str) -> str:
    if valor.lower() in CLAVES_COMUNES or len(set(valor)) == 1 or valor.isspace():
        raise ValueError("Elige una contraseña menos predecible; no uses secuencias como 12345678 ni tu cédula")
    return valor


ClaveNueva = Annotated[str, Field(min_length=8, max_length=64), AfterValidator(validar_clave_nueva)]


class CredencialesLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Permite iniciar sesion a cuentas existentes de administrador y cliente.
    username: str
    password: str


class UsuarioCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Alta administrativa de cuentas cliente: username = cedula del perfil.
    username: str = Field(pattern=r"^\d{10}$", description="Cedula de 10 digitos")
    password: ClaveNueva

class Token(BaseModel):
    access_token: str
    token_type: str

class ClienteBase(BaseModel):
    nombres: str
    apellidos: str
    cedula: str = Field(min_length=10, max_length=10, pattern=r"^\d{10}$")
    telefono: str | None = Field(default=None, max_length=15)
    correo: str | None = Field(default=None, max_length=254)

    @field_validator("correo")
    @classmethod
    def validar_correo(cls, valor):
        import re
        if valor is None or not valor.strip():
            return None
        valor = valor.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", valor):
            raise ValueError("Correo electronico no valido")
        return valor

# M08: esta comprobación aplica SOLO a nuevos clientes. No altera cédulas previas.
# Política local solicitada por el restaurante: prefijo 09 (Guayas),
# tercer dígito 0–5 y verificador Módulo 10 ecuatoriano.
def cedula_09_valida(valor: str) -> bool:
    if not re.fullmatch(r"09[0-5][0-9]{7}", valor):
        return False
    factores = (2, 1, 2, 1, 2, 1, 2, 1, 2)
    total = sum((int(d) * f - 9 if int(d) * f > 9 else int(d) * f)
                for d, f in zip(valor[:9], factores))
    return (10 - total % 10) % 10 == int(valor[-1])


class ClienteCreate(ClienteBase):
    model_config = ConfigDict(extra="forbid")
    cedula: str = Field(pattern=r"^09[0-5][0-9]{7}$", min_length=10, max_length=10)

    @field_validator("cedula")
    @classmethod
    def comprobar_digito_verificador(cls, valor: str) -> str:
        if not cedula_09_valida(valor):
            raise ValueError("La cédula no supera la validación Módulo 10 ecuatoriana")
        return valor

class ClienteRegistroResponse(ClienteBase):
    id: int
    puntos_acumulados: int
    estado_pwa: str
    correo_enviado: bool
    estado_envio: str
    model_config = ConfigDict(from_attributes=True)

class ActivacionCuenta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=256)
    password: ClaveNueva
    nombre_usuario: str | None = Field(
        default=None,
        min_length=3,
        max_length=30,
        pattern=r"^[a-zA-Z0-9_.-]+$"
    )

    @field_validator("nombre_usuario")
    @classmethod
    def normalizar_nombre_usuario(cls, valor):
        if valor is None:
            return None
        return valor.strip().lower()

class CorreoCliente(BaseModel):
    model_config = ConfigDict(extra="forbid")
    correo: str = Field(min_length=5, max_length=254)
    @field_validator("correo")
    @classmethod
    def validar_correo(cls, valor):
        import re
        valor = valor.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", valor):
            raise ValueError("Correo electronico no valido")
        return valor

class ClienteResponse(ClienteBase):
    id: int
    puntos_acumulados: int
    correo_verificado: bool = False
    archivado: bool = False
    nivel_fidelizacion: str = "Basico"
    puntos_historicos: int = 0

    model_config = ConfigDict(from_attributes=True)

class CompraCreate(BaseModel):
    cliente_id: int = Field(gt=0)
    monto_total: float = Field(gt=0)
    detalle: str = Field(min_length=3, max_length=255) # Detalle obligatorio: no se inventa comida

class CompraResponse(BaseModel):
    id: int
    cliente_id: int
    monto_total: float
    detalle: str # <-- NUEVO CAMPO AGREGADO
    puntos_ganados: int # Dato extra para mostrar en la respuesta

    model_config = ConfigDict(from_attributes=True)

# --- Mejora 04: promociones y canje de puntos ---
NivelesFidelizacion = Literal["Basico", "Bronce", "Plata", "Oro", "Diamante"]


class PromocionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str = Field(min_length=3, max_length=100)
    descripcion: str = Field(min_length=3, max_length=255)
    costo_puntos: int = Field(gt=0, le=1000000)
    nivel_minimo: NivelesFidelizacion = "Basico"


class PromocionEstado(BaseModel):
    model_config = ConfigDict(extra="forbid")
    activa: bool


class CanjeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cliente_id: int = Field(gt=0)
    promocion_id: int = Field(gt=0)


# Cambio de contrasena por el propio titular.
class CambioPasswordPropia(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password_actual: str
    password_nueva: ClaveNueva


# Solo el administrador puede restablecer una cuenta cliente existente.
class RestablecerPasswordCliente(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password_nueva: ClaveNueva


# MEJORA 06 DEFINITIVA: recuperación y verificación de correo.
class SolicitudRecuperacion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    identificador: str = Field(min_length=5, max_length=254, validation_alias=AliasChoices("identificador", "cedula"))

    @field_validator("identificador")
    @classmethod
    def validar_identificador(cls, valor):
        valor = valor.strip()
        if re.fullmatch(r"\d{10}", valor) or re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", valor):
            return valor
        raise ValueError("Escribe una cédula de 10 dígitos o un correo válido")

class ConfirmarRecuperacion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=256)
    password: ClaveNueva

class VerificarCorreo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=256)


# Cambios desde Mi cuenta: exige contraseña actual, no basta un JWT robado.
class SolicitudCambioCorreoPropio(CorreoCliente):
    password_actual: str = Field(min_length=1)


# En mostrador: comprobar identidad FÍSICAMENTE antes de solicitar cambio.
# El servidor sí verifica la contraseña del administrador; el documento y
# comprobante deben ser revisados por el personal, no por un checkbox solamente.
class SolicitudCambioCorreoAdmin(CorreoCliente):
    password_admin: str = Field(min_length=1)
    identidad_verificada: bool
    motivo: Literal["sin_correo", "correo_erroneo", "sin_acceso_al_anterior"]


# M07: el frontend NUNCA proporciona el monto_total en el flujo del catalogo.
class ProductoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    codigo: str = Field(min_length=2, max_length=30, pattern=r"^[A-Z0-9_-]+$")
    nombre: str = Field(min_length=2, max_length=100)
    categoria: str = Field(min_length=2, max_length=60)
    descripcion: str = Field(default="", max_length=255)
    precio: Decimal = Field(gt=0, le=9999, max_digits=6, decimal_places=2)
    tipo_producto: Literal["Comida", "Bebida", "Postre", "Combo", "Otro"] = "Comida"
    presentacion: str = Field(default="", max_length=80)
    alergenos: str = Field(default="", max_length=255)
    tiempo_preparacion_min: int = Field(default=0, ge=0, le=180)


class ProductoUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str | None = Field(default=None, min_length=2, max_length=100)
    categoria: str | None = Field(default=None, min_length=2, max_length=60)
    descripcion: str | None = Field(default=None, max_length=255)
    precio: Decimal | None = Field(default=None, gt=0, le=9999, max_digits=6, decimal_places=2)
    tipo_producto: Literal["Comida", "Bebida", "Postre", "Combo", "Otro"] | None = None
    presentacion: str | None = Field(default=None, max_length=80)
    alergenos: str | None = Field(default=None, max_length=255)
    tiempo_preparacion_min: int | None = Field(default=None, ge=0, le=180)
    activo: bool | None = None


class LineaCarrito(BaseModel):
    model_config = ConfigDict(extra="forbid")
    producto_id: int = Field(gt=0)
    cantidad: int = Field(ge=1, le=30)


class CompraCatalogoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cliente_id: int = Field(gt=0)
    items: list[LineaCarrito] = Field(min_length=1, max_length=30)

    @field_validator("items")
    @classmethod
    def evitar_productos_repetidos(cls, lineas):
        ids = [linea.producto_id for linea in lineas]
        if len(set(ids)) != len(ids):
            raise ValueError("No repitas productos: aumenta la cantidad del mismo producto")
        if sum(linea.cantidad for linea in lineas) > 100:
            raise ValueError("Una venta no puede superar las 100 unidades")
        return lineas
