-- Mejora 08 - PRECHEQUEO; no realiza modificaciones
USE iguanatu;
SELECT TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
 WHERE TABLE_SCHEMA='iguanatu' AND (
 (TABLE_NAME='promociones' AND COLUMN_NAME='nivel_minimo') OR
 (TABLE_NAME='productos' AND COLUMN_NAME IN ('tipo_producto','presentacion','alergenos','tiempo_preparacion_min')))
ORDER BY TABLE_NAME, COLUMN_NAME;
SELECT 'clientes' tabla, COUNT(*) registros FROM clientes
UNION ALL SELECT 'compras', COUNT(*) FROM compras
UNION ALL SELECT 'movimientos_puntos', COUNT(*) FROM movimientos_puntos
UNION ALL SELECT 'usuarios', COUNT(*) FROM usuarios
UNION ALL SELECT 'productos', COUNT(*) FROM productos
UNION ALL SELECT 'detalles_compra', COUNT(*) FROM detalles_compra
UNION ALL SELECT 'promociones', COUNT(*) FROM promociones;
