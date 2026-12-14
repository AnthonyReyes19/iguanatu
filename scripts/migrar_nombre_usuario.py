"""Previsualiza o aplica el alta de clientes.nombre_usuario según el modelo local."""
import argparse
from pathlib import Path
import sys

from sqlalchemy import String, UniqueConstraint, inspect
from sqlalchemy.schema import CreateColumn


def plan_migracion(inspector, tabla, esquema, dialecto):
    columna = tabla.c.get("nombre_usuario")
    if columna is None:
        raise SystemExit("El modelo Cliente de esta copia todavía no incluye nombre_usuario.")
    if not isinstance(columna.type, String) or not columna.nullable or columna.server_default is not None:
        raise SystemExit("El modelo define nombre_usuario con un tipo, nulabilidad o valor inicial distinto al esperado. Revisa esa definición.")

    columnas_actuales = inspector.get_columns(tabla.name, schema=esquema)
    indices_actuales = inspector.get_indexes(tabla.name, schema=esquema)
    indices = [(i.name, bool(i.unique)) for i in tabla.indexes if tuple(i.columns.keys()) == (columna.name,)]
    for restriccion in tabla.constraints:
        if isinstance(restriccion, UniqueConstraint) and tuple(restriccion.columns.keys()) == (columna.name,):
            indices.append((restriccion.name or "uq_clientes_nombre_usuario", True))

    entrecomillar = dialecto.identifier_preparer.quote_identifier
    cambios = []
    if not any(c["name"] == columna.name for c in columnas_actuales):
        cambios.append("ADD COLUMN " + str(CreateColumn(columna).compile(dialect=dialecto)))

    for nombre, unico in sorted(set(indices)):
        if any(
            tuple(i.get("column_names") or ()) == (columna.name,) and (not unico or i.get("unique"))
            for i in indices_actuales
        ):
            continue
        if any(i["name"] == nombre for i in indices_actuales):
            raise SystemExit(f"El índice {nombre} ya existe con otra definición. Revísalo antes de continuar.")
        tipo = "UNIQUE KEY" if unico else "KEY"
        cambios.append(f"ADD {tipo} {entrecomillar(nombre)} ({entrecomillar(columna.name)})")

    if not cambios:
        return None
    destino = f"{entrecomillar(esquema)}.{entrecomillar(tabla.name)}"
    return f"ALTER TABLE {destino}\n    " + ",\n    ".join(cambios)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aplicar", action="store_true", help="Ejecuta el SQL revisado.")
    parser.add_argument("--esquema", help="Nombre exacto de la base MySQL al aplicar.")
    argumentos = parser.parse_args()
    if argumentos.aplicar and not argumentos.esquema:
        parser.error("--aplicar requiere --esquema con el nombre mostrado en la vista previa")

    backend = Path.cwd() / "backend"
    if not all((backend / nombre).is_file() for nombre in ("database.py", "models.py")):
        raise SystemExit("Ejecuta este archivo desde la raíz del proyecto IguanaTu.")
    sys.path.insert(0, str(backend))

    from database import engine
    from models import Cliente

    if engine.dialect.name != "mysql":
        raise SystemExit("DATABASE_URL debe apuntar al servidor MySQL que usa IguanaTu.")
    with engine.connect() as conexion:
        esquema = conexion.exec_driver_sql("SELECT DATABASE()").scalar_one()
        if not esquema or (argumentos.esquema and argumentos.esquema != esquema):
            raise SystemExit(f"Esquema de la conexión: {esquema!r}. Verifica la configuración antes de aplicar.")
        print(f"Esquema de la conexión: {esquema}")
        sql = plan_migracion(inspect(conexion), Cliente.__table__, esquema, conexion.dialect)
        if not sql:
            print("La columna y los índices que pide el modelo ya existen.")
            return
        print(sql + ";", flush=True)
        if argumentos.aplicar:
            conexion.exec_driver_sql(sql)
            conexion.commit()
            restante = plan_migracion(inspect(conexion), Cliente.__table__, esquema, conexion.dialect)
            if restante is not None:
                raise SystemExit("MySQL ejecutó el cambio, pero la verificación encontró una diferencia pendiente.")
            print("Columna nombre_usuario e índices verificados.")
        else:
            print("Vista previa. Confirma el esquema antes de ejecutar con --aplicar.")


if __name__ == "__main__":
    main()
