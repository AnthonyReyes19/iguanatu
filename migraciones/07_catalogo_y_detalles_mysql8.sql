-- MEJORA 07 IguanaTu | MySQL 8 | Requiere respaldo previo.
-- SOLO crea nuevas tablas: NO UPDATE/DELETE/ALTER de datos historicos.
-- Ejecutar una sola vez con FastAPI detenido y con la base correcta seleccionada.
USE iguanatu;

CREATE TABLE IF NOT EXISTS productos (
    id INT NOT NULL AUTO_INCREMENT,
    codigo VARCHAR(30) NOT NULL,
    nombre VARCHAR(100) NOT NULL,
    categoria VARCHAR(60) NOT NULL,
    descripcion VARCHAR(255) NOT NULL DEFAULT '',
    precio DECIMAL(10, 2) NOT NULL,
    activo TINYINT(1) NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_productos_codigo (codigo),
    CONSTRAINT chk_productos_precio_positivo CHECK (precio > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS detalles_compra (
    id INT NOT NULL AUTO_INCREMENT,
    compra_id INT NOT NULL,
    producto_id INT NOT NULL,
    codigo_producto VARCHAR(30) NOT NULL,
    nombre_producto VARCHAR(100) NOT NULL,
    categoria_producto VARCHAR(60) NOT NULL,
    cantidad INT NOT NULL,
    precio_unitario DECIMAL(10, 2) NOT NULL,
    subtotal DECIMAL(10, 2) NOT NULL,
    PRIMARY KEY (id),
    KEY ix_detalles_compra_compra_id (compra_id),
    KEY ix_detalles_compra_producto_id (producto_id),
    CONSTRAINT fk_detalles_compra_compras FOREIGN KEY (compra_id) REFERENCES compras(id),
    CONSTRAINT fk_detalles_compra_productos FOREIGN KEY (producto_id) REFERENCES productos(id),
    CONSTRAINT chk_detalles_compra_cantidad CHECK (cantidad >= 1),
    CONSTRAINT chk_detalles_compra_subtotal CHECK (subtotal >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Verificaciones, sin cambios de registros:
SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES
WHERE TABLE_SCHEMA='iguanatu' AND TABLE_NAME IN ('productos', 'detalles_compra') ORDER BY TABLE_NAME;
SELECT 'clientes' tabla, COUNT(*) registros FROM clientes
UNION ALL SELECT 'compras', COUNT(*) FROM compras
UNION ALL SELECT 'movimientos_puntos', COUNT(*) FROM movimientos_puntos
UNION ALL SELECT 'usuarios', COUNT(*) FROM usuarios;
