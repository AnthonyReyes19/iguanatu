USE iguanatu;
-- Ejecutar ANTES de 06_definitiva_mysql8.sql; solo SELECT/SHOW.
SELECT TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'iguanatu'
  AND ((TABLE_NAME='clientes' AND COLUMN_NAME IN ('correo','correo_verificado','archivado','correo_pendiente'))
    OR (TABLE_NAME='usuarios' AND COLUMN_NAME IN ('activo','token_activacion_hash','token_reset_hash')))
ORDER BY TABLE_NAME, COLUMN_NAME;
SELECT 'clientes' AS tabla, COUNT(*) AS filas FROM clientes
UNION ALL SELECT 'compras', COUNT(*) FROM compras
UNION ALL SELECT 'movimientos_puntos', COUNT(*) FROM movimientos_puntos
UNION ALL SELECT 'usuarios', COUNT(*) FROM usuarios;
