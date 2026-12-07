-- IguanaTu / Migracion 02: relacionar movimientos_puntos con compras.
-- EJECUTAR UNA SOLA VEZ en MySQL Workbench, despues de exportar un respaldo.
-- NO borra tablas ni cambia montos, saldos ni los movimientos existentes.
-- Requiere MySQL 8 y permiso para ALTER TABLE.
-- Si la columna compra_id ya existe, NO volver a ejecutar estas sentencias.
USE iguanatu;

-- Comprobar esquema previo (antes de ejecutar ALTER si tienes dudas):
-- SHOW COLUMNS FROM movimientos_puntos LIKE 'compra_id';

-- Las filas historicas quedan con compra_id = NULL a proposito.
ALTER TABLE movimientos_puntos
    ADD COLUMN compra_id INT NULL;

CREATE INDEX idx_movimientos_puntos_compra_id
    ON movimientos_puntos (compra_id);

ALTER TABLE movimientos_puntos
    ADD CONSTRAINT fk_movimientos_puntos_compra
    FOREIGN KEY (compra_id) REFERENCES compras(id)
    ON DELETE RESTRICT ON UPDATE RESTRICT;

-- VERIFICACIONES DESPUES DE LA MIGRACION:
SELECT COUNT(*) AS movimientos_sin_vinculo
FROM movimientos_puntos
WHERE compra_id IS NULL;

SELECT COUNT(*) AS movimientos_con_vinculo
FROM movimientos_puntos
WHERE compra_id IS NOT NULL;

-- NOTA: "sin vinculo" sera inicialmente un numero alto y es ESPERADO.
-- No asignar IDs historicos con coincidencias aproximadas de fecha o importe.
