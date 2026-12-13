"""Prepara las tablas de fidelización en el esquema MySQL configurado para IguanaTu."""
import argparse

from sqlalchemy import UniqueConstraint, inspect, select
from sqlalchemy.dialects.mysql import insert

from database import engine
from modelos_fidelizacion import BaseFidelizacion, ConfiguracionFidelizacion


def preparar_tablas(bind):
    BaseFidelizacion.metadata.create_all(bind, checkfirst=True)
    with bind.begin() as conexion:
        if bind.dialect.name == "mysql":
            inicial = insert(ConfiguracionFidelizacion.__table__).values(id=1)
            conexion.execute(inicial.on_duplicate_key_update(id=ConfiguracionFidelizacion.id))
        elif conexion.execute(select(ConfiguracionFidelizacion.id).where(ConfiguracionFidelizacion.id == 1)).scalar_one_or_none() is None:
            conexion.execute(ConfiguracionFidelizacion.__table__.insert().values(id=1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--esquema", required=True, help="Nombre exacto del esquema que se preparará")
    args = parser.parse_args()
    if engine.dialect.name != "mysql" or engine.url.database != args.esquema:
        parser.error("El MySQL de la configuración local debe apuntar al esquema indicado")
    tablas_m08 = {"clientes", "usuarios", "promociones", "compras", "movimientos_puntos", "parametros"}
    with engine.connect() as conexion:
        seleccion = conexion.exec_driver_sql("SELECT DATABASE()").scalar_one()
        if seleccion != args.esquema:
            parser.error("El esquema seleccionado por MySQL no coincide con el indicado")
        inspeccion = inspect(conexion)
        existentes = set(inspeccion.get_table_names())
        faltantes = tablas_m08 - existentes
        if faltantes:
            parser.error("Faltan tablas M08: " + ", ".join(sorted(faltantes)))
        tablas_fidelizacion = {tabla.name for tabla in BaseFidelizacion.metadata.sorted_tables}
        for nombre in tablas_m08 | (existentes & tablas_fidelizacion):
            gestor = inspeccion.get_table_options(nombre).get("mysql_engine", "")
            if gestor.lower() != "innodb":
                parser.error("La tabla " + nombre + " debe usar InnoDB para poder confirmar de forma transaccional")
        for tabla in BaseFidelizacion.metadata.sorted_tables:
            if tabla.name in existentes:
                columnas = {c["name"] for c in inspeccion.get_columns(tabla.name)}
                if columnas != set(tabla.columns.keys()):
                    parser.error("La tabla " + tabla.name + " tiene una estructura diferente")
                unicas = {frozenset(c["column_names"]) for c in inspeccion.get_unique_constraints(tabla.name)}
                esperadas = {frozenset(c.columns.keys()) for c in tabla.constraints if isinstance(c, UniqueConstraint)}
                if not esperadas <= unicas:
                    parser.error("La tabla " + tabla.name + " carece de una restricción única de fidelización")
    preparar_tablas(engine)
    print("Tablas de fidelización preparadas en", args.esquema)


if __name__ == "__main__":
    main()
