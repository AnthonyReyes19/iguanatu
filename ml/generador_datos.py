"""Crea datos sintéticos con detalle y precio coherentes para IguanaTu.

¡ATENCIÓN! Por defecto NUNCA elimina datos ni agrega duplicados.
Reiniciar deliberadamente una BASE DE PRUEBAS exige:
    python ml/generador_datos.py --clientes 2000 --reiniciar --confirmar-borrado
Antes: exportar un respaldo SQL de la base existente.
"""

import argparse
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from dotenv import load_dotenv
from faker import Faker
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))
from database import Base  # noqa: E402
from models import Cliente, Compra, MovimientoPunto, Parametro, Usuario  # noqa: E402
import security  # noqa: E402
from catalogo_iguanatu import generar_compra  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL")
if not SQLALCHEMY_DATABASE_URL:
    raise RuntimeError("Falta DATABASE_URL en el .env del proyecto")

engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
fake = Faker("es_ES")


def cedula_demo(rng):
    """Construye una cédula DEMO con provincia 09 y dígito verificador válido.

    Usar solo para simulación; no identifica ni comprueba personas reales.
    """
    nueve_digitos = "09" + str(rng.randint(0, 5)) + f"{rng.randint(0, 999999):06d}"
    productos = [int(d) * (2 if indice % 2 == 0 else 1) for indice, d in enumerate(nueve_digitos)]
    suma = sum(x - 9 if x > 9 else x for x in productos)
    verificador = (10 - suma % 10) % 10
    return nueve_digitos + str(verificador)


def preparar_base(reiniciar, confirmar_borrado):
    if reiniciar:
        if not confirmar_borrado:
            raise SystemExit(
                "ABORTADO: --reiniciar borra TODAS las tablas de esta base. "
                "Haz un respaldo y añade --confirmar-borrado solo si es de pruebas."
            )
        print("⚠️ Eliminando TODAS las tablas de la base de PRUEBAS elegida...")
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
    else:
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            if (db.query(Cliente).count() or db.query(Compra).count()
                    or db.query(Usuario).count()):
                raise SystemExit(
                    "ABORTADO: ya existen datos. No se modificó nada. "
                    "Para regenerar una base EXCLUSIVAMENTE de pruebas, "
                    "haz respaldo y usa --reiniciar --confirmar-borrado."
                )


def generar_datos_sinteticos(num_clientes=2000, semilla=42):
    random.seed(semilla)
    Faker.seed(semilla)
    fake.seed_instance(semilla)

    clave_admin = os.getenv("IGUANATU_DEMO_ADMIN_PASSWORD")
    clave_cliente = os.getenv("IGUANATU_DEMO_CLIENT_PASSWORD")
    if not clave_admin or not clave_cliente or len(clave_admin) < 10 or len(clave_cliente) < 10:
        raise SystemExit(
            "Establece IGUANATU_DEMO_ADMIN_PASSWORD e "
            "IGUANATU_DEMO_CLIENT_PASSWORD con al menos 10 caracteres. "
            "No uses '123' ni claves reales de producción."
        )

    with SessionLocal() as db:
        db.add(Usuario(
            username="admin1",
            hashed_password=security.get_password_hash(clave_admin),
            rol="admin",
        ))
        parametro = Parametro(puntos_por_dolar=1, umbral_riesgo_alto=0.7)
        db.add(parametro)
        db.flush()

        password_hash_cliente = security.get_password_hash(clave_cliente)
        cedulas_usadas = set()
        total_compras = 0
        fecha_base = datetime.now(timezone.utc).replace(tzinfo=None)

        for i in range(num_clientes):
            while True:
                cedula = cedula_demo(random)
                if cedula not in cedulas_usadas:
                    cedulas_usadas.add(cedula)
                    break

            db.add(Usuario(username=cedula, hashed_password=password_hash_cliente, rol="cliente"))
            cliente = Cliente(
                nombres=fake.first_name(),
                apellidos=fake.last_name(),
                cedula=cedula,
                telefono=f"09{random.randint(10000000, 99999999)}",
                puntos_acumulados=0,
            )
            db.add(cliente)
            db.flush()  # permite obtener cliente.id sin hacer commit todavía

            for _ in range(random.randint(1, 15)):
                detalle, monto = generar_compra(random)
                fecha_compra = fecha_base - timedelta(
                    days=random.randint(0, 180),
                    hours=random.randint(0, 23),
                    minutes=random.randint(0, 59),
                )
                compra_nueva = Compra(
                    cliente_id=cliente.id,
                    detalle=detalle,
                    monto_total=monto,
                    fecha=fecha_compra,
                )
                db.add(compra_nueva)
                puntos = int(Decimal(str(monto)) * parametro.puntos_por_dolar)
                cliente.puntos_acumulados += puntos
                # Relacion ORM: SQLAlchemy establece compra_id al guardar.
                db.add(MovimientoPunto(
                    cliente_id=cliente.id,
                    compra=compra_nueva,
                    cantidad=puntos,
                    tipo="acumulacion",
                    fecha=fecha_compra,
                ))
                total_compras += 1

            db.commit()
            if (i + 1) % 250 == 0:
                print(f"Registrados {i + 1}/{num_clientes} clientes...")

    print(f"✅ Datos sintéticos: {num_clientes} clientes, {total_compras} compras.")
    print("✅ Cada compra tiene plato(s), monto calculado y puntos correspondientes.")
    print("⚠️ Los precios del catálogo son exclusivamente DEMOSTRATIVOS.")


def main():
    parser = argparse.ArgumentParser(description="Generador sintético para IguanaTu")
    parser.add_argument("--clientes", type=int, default=2000)
    parser.add_argument("--semilla", type=int, default=42)
    parser.add_argument("--reiniciar", action="store_true", help="Borra TODAS las tablas (solo datos demo)")
    parser.add_argument("--confirmar-borrado", action="store_true", help="Confirmación adicional para --reiniciar")
    args = parser.parse_args()

    if not 1 <= args.clientes <= 100000:
        parser.error("--clientes debe estar entre 1 y 100000")
    # Validar las contraseñas ANTES de modificar las tablas.
    for nombre in ("IGUANATU_DEMO_ADMIN_PASSWORD", "IGUANATU_DEMO_CLIENT_PASSWORD"):
        valor = os.getenv(nombre)
        if not valor or len(valor) < 10:
            parser.error(f"Define {nombre} (mínimo 10 caracteres) antes de continuar")

    preparar_base(args.reiniciar, args.confirmar_borrado)
    generar_datos_sinteticos(args.clientes, args.semilla)


if __name__ == "__main__":
    main()
