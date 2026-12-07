-- IGUANATU MEJORA 06 DEFINITIVA: ejecutar UNA VEZ sobre copia respaldada.
-- Diseñada para la base actual que NO ha recibido la Mejora 06 anterior.
-- No ejecuta DELETE, DROP, TRUNCATE ni modifica compras, puntos o contraseñas.
USE iguanatu;

-- 1) Perfil: correo y validación, archivo reversible.
ALTER TABLE clientes
  ADD COLUMN correo VARCHAR(254) NULL,
  ADD COLUMN correo_verificado TINYINT(1) NOT NULL DEFAULT 0,
  ADD COLUMN correo_pendiente VARCHAR(254) NULL,
  ADD COLUMN correo_verificacion_hash VARCHAR(64) NULL,
  ADD COLUMN correo_verificacion_expira DATETIME NULL,
  ADD COLUMN archivado TINYINT(1) NOT NULL DEFAULT 0,
  ADD COLUMN archivado_en DATETIME NULL;

-- 2) Cuenta PWA: estados y tokens de activación/recuperación.
-- DEFAULT 1 mantiene el estado de cuentas anteriores.
ALTER TABLE usuarios
  ADD COLUMN activo TINYINT(1) NOT NULL DEFAULT 1,
  ADD COLUMN token_activacion_hash VARCHAR(64) NULL,
  ADD COLUMN token_activacion_expira DATETIME NULL,
  ADD COLUMN token_reset_hash VARCHAR(64) NULL,
  ADD COLUMN token_reset_expira DATETIME NULL;

CREATE INDEX ix_clientes_correo ON clientes (correo);
CREATE INDEX ix_clientes_verificacion_hash ON clientes (correo_verificacion_hash);
CREATE INDEX ix_usuarios_token_activacion_hash ON usuarios (token_activacion_hash);
CREATE INDEX ix_usuarios_token_reset_hash ON usuarios (token_reset_hash);

-- 3) Comprobaciones (ningún cliente sintético antiguo recibe correo automáticamente).
SELECT COUNT(*) AS clientes_existentes FROM clientes;
SELECT COUNT(*) AS compras_existentes FROM compras;
SELECT COUNT(*) AS movimientos_existentes FROM movimientos_puntos;
SHOW COLUMNS FROM clientes LIKE 'archivado';
SHOW COLUMNS FROM clientes LIKE 'correo';
SHOW COLUMNS FROM usuarios LIKE 'token_reset_hash';
