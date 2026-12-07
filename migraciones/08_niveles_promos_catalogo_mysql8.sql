-- IGUANATU M08 - MySQL 8 - UNA SOLA VEZ DESPUES DEL RESPALDO
-- No elimina ni cambia compras, puntos, clientes ni cupones.
-- REQUIERE previamente tablas M07 productos y detalles_compra.
-- Prechequeo: deben existir cero columnas M08; si hay algunas, NO repetir.
USE iguanatu;

ALTER TABLE promociones
  ADD COLUMN nivel_minimo VARCHAR(20) NOT NULL DEFAULT 'Basico' AFTER activa;

ALTER TABLE productos
  ADD COLUMN tipo_producto VARCHAR(20) NOT NULL DEFAULT 'Comida' AFTER precio,
  ADD COLUMN presentacion VARCHAR(80) NOT NULL DEFAULT '' AFTER tipo_producto,
  ADD COLUMN alergenos VARCHAR(255) NOT NULL DEFAULT '' AFTER presentacion,
  ADD COLUMN tiempo_preparacion_min INT NOT NULL DEFAULT 0 AFTER alergenos;

-- Solo consultas posteriores a ALTER; no recalcula saldos ni niveles persistidos.
SELECT TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
 WHERE TABLE_SCHEMA='iguanatu' AND (
 (TABLE_NAME='promociones' AND COLUMN_NAME='nivel_minimo') OR
 (TABLE_NAME='productos' AND COLUMN_NAME IN ('tipo_producto','presentacion','alergenos','tiempo_preparacion_min')))
 ORDER BY TABLE_NAME, COLUMN_NAME;
SELECT 'clientes' tabla, COUNT(*) registros FROM clientes
UNION ALL SELECT 'compras', COUNT(*) FROM compras
UNION ALL SELECT 'movimientos_puntos', COUNT(*) FROM movimientos_puntos
UNION ALL SELECT 'usuarios', COUNT(*) FROM usuarios;
