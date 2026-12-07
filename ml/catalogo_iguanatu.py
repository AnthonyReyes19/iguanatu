"""Catálogo ilustrativo para compras SINTÉTICAS de IguanaTu.

Los nombres están inspirados en la oferta publicada del restaurante.
LOS PRECIOS SON SIMULADOS: sustituirlos por los oficiales antes de usarlos
para operaciones reales. Cada precio se expresa en centavos para evitar
errores de redondeo con floats al construir el total.
"""

import random
from decimal import Decimal

# singular, plural, precio en centavos, peso relativo para el generador
PRODUCTOS_DEMO = (
    ("Gaseosa", "Gaseosas", 175, 7),
    ("Agua", "Aguas", 150, 4),
    ("Limonada", "Limonadas", 225, 5),
    ("Papas Tradicionales", "Porciones de Papas Tradicionales", 350, 5),
    ("Papas Cheddar Bacon", "Porciones de Papas Cheddar Bacon", 500, 4),
    ("Nachos", "Porciones de Nachos", 450, 3),
    ("Hot Dog Tradicional", "Hot Dogs Tradicionales", 375, 3),
    ("Hamburguesa de la Casa", "Hamburguesas de la Casa", 575, 9),
    ("Hamburguesa Hawaiana", "Hamburguesas Hawaianas", 725, 8),
    ("Hamburguesa Mexicana", "Hamburguesas Mexicanas", 750, 5),
    ("Hamburguesa Pollo Crispy", "Hamburguesas Pollo Crispy", 675, 6),
    ("Pizza Burger", "Pizza Burgers", 850, 4),
    ("Burrito de Pollo", "Burritos de Pollo", 650, 4),
    ("Burrito Mixto", "Burritos Mixtos", 750, 3),
    ("Combo Solo Mío", "Combos Solo Mío", 1050, 7),
    ("Combo Tuyo y Mío", "Combos Tuyo y Mío", 1650, 5),
    ("Porción de 15 Alitas", "Porciones de 15 Alitas", 1450, 4),
    ("Porción de 30 Alitas", "Porciones de 30 Alitas", 2650, 2),
    ("Porción de 70 Alitas", "Porciones de 70 Alitas", 4450, 1),
)


def generar_compra(rng=None):
    """Devuelve (detalle, monto_total) coherentes entre sí.

    Se seleccionan de 1 a 3 productos distintos. Cada línea contiene
    cantidades explícitas; el monto es la suma EXACTA de precios demo.
    No representa una venta real ni impone precios al POS.
    """
    rng = rng or random
    cantidad_tipos = rng.choices([1, 2, 3], weights=[45, 40, 15], k=1)[0]
    disponibles = list(PRODUCTOS_DEMO)
    seleccionados = []

    # Selección ponderada SIN repetir el mismo tipo de producto.
    for _ in range(cantidad_tipos):
        elegido = rng.choices(disponibles, weights=[p[3] for p in disponibles], k=1)[0]
        seleccionados.append(elegido)
        disponibles.remove(elegido)

    descripcion = []
    total_centavos = 0
    for singular, plural, precio_centavos, _ in seleccionados:
        cantidad = rng.choices([1, 2, 3], weights=[70, 23, 7], k=1)[0]
        if precio_centavos >= 2650:
            cantidad = 1  # evita importes improbables con porciones grandes
        descripcion.append(f"{cantidad} {singular if cantidad == 1 else plural}")
        total_centavos += cantidad * precio_centavos

    detalle = " + ".join(descripcion)
    if len(detalle) > 255:
        raise ValueError("El detalle generado supera el VARCHAR(255) de compras")

    total = Decimal(total_centavos) / Decimal(100)
    return detalle, float(total)
