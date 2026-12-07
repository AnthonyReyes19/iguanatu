-- PRECHEQUEO M07; solamente lectura
USE iguanatu;
SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES
WHERE TABLE_SCHEMA='iguanatu' AND TABLE_NAME IN ('productos', 'detalles_compra') ORDER BY TABLE_NAME;
SELECT 'clientes' tabla, COUNT(*) registros FROM clientes
UNION ALL SELECT 'compras', COUNT(*) FROM compras
UNION ALL SELECT 'movimientos_puntos', COUNT(*) FROM movimientos_puntos
UNION ALL SELECT 'usuarios', COUNT(*) FROM usuarios;
SELECT COUNT(*) AS acumulaciones_sin_vincular FROM movimientos_puntos
WHERE tipo='acumulacion' AND compra_id IS NULL;
