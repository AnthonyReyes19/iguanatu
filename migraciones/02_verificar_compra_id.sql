-- IguanaTu: comprobaciones de solo lectura.
USE iguanatu;

-- 1) Verifica que la columna y su relacion existan.
SHOW COLUMNS FROM movimientos_puntos LIKE 'compra_id';

-- 2) Los movimientos antiguos se quedan sin vinculo intencionalmente.
SELECT
    COUNT(*) AS total_movimientos,
    SUM(CASE WHEN compra_id IS NULL THEN 1 ELSE 0 END) AS historicos_sin_vinculo,
    SUM(CASE WHEN compra_id IS NOT NULL THEN 1 ELSE 0 END) AS movimientos_vinculados
FROM movimientos_puntos;

-- 3) Compras recientes y puntos EXACTOS si tienen movimiento vinculado.
SELECT
    c.id AS compra_id,
    c.detalle,
    c.monto_total,
    CASE WHEN COUNT(mp.id) = 0 THEN NULL ELSE SUM(mp.cantidad) END
        AS puntos_ganados_exactos,
    cl.puntos_acumulados AS saldo_actual
FROM compras c
JOIN clientes cl ON cl.id = c.cliente_id
LEFT JOIN movimientos_puntos mp
    ON mp.compra_id = c.id AND mp.tipo = 'acumulacion'
GROUP BY c.id, c.detalle, c.monto_total, cl.puntos_acumulados
ORDER BY c.id DESC LIMIT 20;

-- 4) Para una compra nueva el siguiente resultado debe ser cero.
-- Si hay filas, algun movimiento apunta a una compra de OTRO cliente.
SELECT mp.id, mp.cliente_id AS cliente_movimiento,
       c.cliente_id AS cliente_compra, mp.compra_id
FROM movimientos_puntos mp
JOIN compras c ON c.id = mp.compra_id
WHERE mp.cliente_id <> c.cliente_id;
