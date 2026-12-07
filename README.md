# IguanaTu — Sistema de fidelización

Prototipo académico para el restaurante IguanaTu, desarrollado para el trabajo de integración curricular de la carrera de Software de la Universidad de Guayaquil.

**Tema:** Desarrollo de un prototipo web con aprendizaje automático para estimar riesgo de abandono y apoyar la fidelización del restaurante IguanaTu.

**Integrantes:** Estacio Anilema Gregory Anthony y Reyes Pazos Anthony Josue.

## Estado del proyecto

Base funcional de la Mejora 8 del desarrollo. Incluye administración de clientes, autenticación JWT, activación y recuperación de cuentas, catálogo, registro manual de consumos, puntos, niveles, promociones, cupones, PWA y análisis demostrativo de riesgo con Random Forest. La importación de compras XLSX del facturador externo corresponde a la siguiente mejora y aún no está implementada.

El modelo actual usa recencia, frecuencia y gasto promedio por compra (RFM). Los resultados son demostrativos, basados en datos sintéticos; no constituyen una validación predictiva con clientes reales. El proyecto no sustituye al sistema de facturación del restaurante.

## Tecnologías

- Backend: Python, FastAPI, SQLAlchemy, Pydantic y JWT.
- Base de datos: MySQL 8.0.
- Interfaces: React, Vite y Axios; PWA para clientes.
- Aprendizaje automático: pandas, NumPy, scikit-learn y Joblib.
- Correo: SMTP de Brevo (opcional en desarrollo).

## Estructura

```text
iguanatu/
├── admin-web/       Panel administrativo
├── backend/         API, modelos, seguridad y dependencias Python
├── client-app/      Aplicación web progresiva del cliente
├── ml/              Generador sintético, entrenamiento, evaluación y modelo
├── migraciones/     Scripts SQL históricos de actualización
├── pruebas/         Pruebas automatizadas
├── scripts/         Herramientas de mantenimiento y comprobación
├── .env.example     Plantilla de configuración sin secretos
├── .gitignore
└── README.md
```

## Instalación local (Windows / PowerShell)

Instalar Git, Python y Node.js en versiones compatibles con las dependencias del proyecto (preferiblemente las mismas que usa el equipo), MySQL Server 8.0, MySQL Workbench y VS Code.

```powershell
cd $HOME
git clone https://github.com/AnthonyReyes19/iguanatu.git
cd iguanatu
git switch dev
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
```

Si PowerShell bloquea la activación del entorno, ejecutar `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` en esa terminal y reintentar.

```powershell
cd admin-web
npm ci
cd ..\client-app
npm ci
cd ..
```

## Base de datos local

Crear un esquema vacío y una cuenta de aplicación con permisos limitados al esquema. Ejecutar con una cuenta administrativa de MySQL, sustituyendo la contraseña de ejemplo antes de ejecutar:

```sql
CREATE DATABASE IF NOT EXISTS iguanatu CHARACTER SET utf8mb4;
CREATE USER 'iguanatu_app'@'localhost' IDENTIFIED BY 'REEMPLAZAR_CLAVE';
GRANT ALL PRIVILEGES ON iguanatu.* TO 'iguanatu_app'@'localhost';
```

Si el usuario ya existe, revisar sus permisos en lugar de volver a crearlo.

Elegir **una** de las dos alternativas siguientes:

- Restaurar en el esquema vacío una copia SQL de desarrollo autorizada, anonimizada y sin credenciales reutilizables ni tokens. En Workbench: Server → Data Import → Import from Self-Contained File → Default Target Schema: iguanatu. No importar sobre una base con datos que se quieran conservar. No ejecutar el generador ni las migraciones históricas después de restaurar una copia que ya contiene la Mejora 08.
- Crear una base sintética independiente mediante el generador (ver apartado siguiente). No se necesita restaurar un respaldo para esta alternativa.

## Configuración privada

Desde la raíz del repositorio:

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Editar `.env` con los valores locales de `DATABASE_URL` y `SECRET_KEY` (utilizar la clave aleatoria generada). Codificar los caracteres reservados de URL de la contraseña MySQL cuando corresponda. Mantener `IGUANATU_EMAIL_MODE=disabled` inicialmente. Usar credenciales SMTP propias y únicamente destinatarios de prueba autorizados si se habilita el correo real. Nunca guardar `.env` en Git.

Para comprobar la conexión:

```powershell
cd backend
python -c "from database import engine; from sqlalchemy import text; c=engine.connect(); print(c.execute(text('SELECT DATABASE()')).scalar()); c.close()"
cd ..
```

### Alternativa: generar datos sintéticos

Solo si se eligió una base local vacía, definir en `.env` dos contraseñas de demostración distintas, de al menos 10 caracteres, en `IGUANATU_DEMO_ADMIN_PASSWORD` e `IGUANATU_DEMO_CLIENT_PASSWORD`. Luego ejecutar desde la raíz:

```powershell
python ml/generador_datos.py --clientes 2000 --semilla 42
```

El generador crea el administrador `admin1`, clientes y compras de demostración. La contraseña del administrador es la definida localmente para la generación. No utilizar `--reiniciar` sobre una base con registros que se quieran conservar. Los datos generados son independientes del respaldo histórico y las fechas dependen del momento de generación.

## Ejecutar los servicios

Abrir tres terminales en la raíz del repositorio.

**Terminal 1 — Backend**

```powershell
.\.venv\Scripts\Activate.ps1
cd backend
python -m uvicorn main:app --reload
```

**Terminal 2 — Administración**

```powershell
cd admin-web
npm run dev
```

**Terminal 3 — PWA**

```powershell
cd client-app
npm run dev
```

| Servicio | Dirección local |
| --- | --- |
| FastAPI / Swagger | http://127.0.0.1:8000/docs |
| Administración | http://localhost:5173 |
| PWA cliente | http://localhost:5174 |

Utilizar cuentas locales de prueba. Verificar que FastAPI inicie correctamente y cargue el modelo Random Forest incluido. Mantener versiones de scikit-learn compatibles con las utilizadas para serializar el modelo. Cargar únicamente archivos Joblib de origen confiable.

## Pruebas

Desde la raíz, con el entorno Python activo:

```powershell
python -m pytest -v pruebas/test_seguridad.py
cd admin-web
npm run lint
npm run build
cd ..\client-app
npm run lint
npm run build
cd ..
```

Las pruebas del backend utilizan SQLite temporal y correo simulado/deshabilitado. No sustituyen las pruebas de integración con MySQL y Brevo. Registrar los resultados obtenidos en cada computadora.

## Control de versiones

- `main`: versiones verificadas.
- `dev`: integración de cambios.
- `feature/...`: ramas de trabajo de cada integrante.

Antes de comenzar una nueva tarea, comprobar `git status`, actualizar `dev` y crear una rama propia. Integrar los cambios mediante Pull Requests hacia `dev`; publicar en `main` después de verificar su funcionamiento.

## Seguridad y alcance

No publicar credenciales, archivos `.env`, respaldos SQL con datos, hashes de contraseñas, tokens activos ni evidencias con información personal. GitHub almacena el código; no sincroniza las bases de datos locales. Las migraciones históricas se conservan para documentación y actualización de esquemas antiguos, no para volver a ejecutarlas en una base actualizada.

Siguientes etapas: importación XLSX con vista previa y prevención de duplicados, acreditación de puntos, evaluación académica del modelo, reportes, despliegue demostrativo y pruebas integrales.
