# AdTech — parte 2: API

Implementación de la segunda parte del TP MLOps 2026, reconstruida a partir del enunciado y del ZIP `tp-mlops.zip` recibido el 11/12/2026. No es una recuperación byte a byte del código del chat: el enlace compartido no permitió leer su contenido ni descargar sus archivos.

El paquete contiene exclusivamente la API, sus pruebas y documentación. No modifica el pipeline, el esquema ni la infraestructura de tus compañeros. La API lee la tabla que ya definieron; no calcula modelos, no carga recomendaciones y no crea tablas al arrancar.

## Empezar

Necesitás Python 3.12 o superior y acceso a una PostgreSQL con la tabla y datos del proyecto. Desde esta carpeta:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
# Completar .env con la conexión a una base existente.
python -m uvicorn app.main:app --env-file .env --host 0.0.0.0 --port 8000
```

En Windows, la activación es `.venv\Scripts\activate`. La carga de `.env` la hace `--env-file`; las variables también pueden inyectarse directamente en el entorno. No incluir el archivo con credenciales en Git ni en la imagen.

Abrir `http://localhost:8000/docs` para probar desde Swagger. `/health` informa si el proceso está vivo; `/ready` comprueba conexión, acceso y columnas de la tabla. Una tabla vacía puede estar lista: `/ready` no demuestra que el pipeline haya cargado recomendaciones.

## Rutas

| Método y ruta | Resultado |
|---|---|
| `GET /recommendations/{advertiser_id}/{model}` | Productos de un advertiser y modelo, ordenados por `rank` ascendente. |
| `GET /history/{advertiser_id}/` | Ambos modelos en una ventana de siete días calendario inclusiva, de fecha−6 a fecha. |
| `GET /stats/` | Advertisers con recomendaciones, cantidad de filas por modelo y coincidencia entre modelos. |
| `GET /` o `GET /health` | Estado del proceso, sin consultar la base. |
| `GET /ready` | Acceso a PostgreSQL y al contrato de columnas. |

Modelos aceptados sin distinguir mayúsculas: `TopCTR`, `topctr`, `top_ctr`, `TopProduct`, `topproduct`, `top_product`. La respuesta usa los nombres de la base: `top_ctr` y `top_product`. Los identificadores de advertisers y productos conservan su capitalización.

Las tres rutas principales aceptan `?as_of=YYYY-MM-DD`. Esta fecha explícita tiene prioridad sobre la política configurada; permite probar los datos de la cátedra sin cambiar el reloj. Ejemplos (reemplazar el advertiser por uno presente en la base):

```bash
curl http://localhost:8000/ready
curl 'http://localhost:8000/recommendations/IDOFCO721HTJGDH7332G/TopCTR?as_of=2026-12-11'
curl 'http://localhost:8000/history/IDOFCO721HTJGDH7332G/?as_of=2026-12-11'
curl 'http://localhost:8000/stats/?as_of=2026-12-11'
```

Ejemplo ilustrativo de recomendaciones, no datos reales del pipeline:

```json
{
  "advertiser_id": "ADV_DEMO",
  "model": "top_ctr",
  "date": "2026-12-11",
  "recommendations": [
    {"product_id": "producto_a", "rank": 1, "score": 0.15},
    {"product_id": "producto_b", "rank": 2, "score": 0.10}
  ]
}
```

No se recibe `user_id`: aunque la introducción del TP habla de navegación de usuarios, los modelos y logs suministrados producen recomendaciones por advertiser, sin personalización por usuario.

## Fechas: diferencia explícita con D16 del ZIP

| Configuración | Sin `as_of` |
|---|---|
| `API_DATE_POLICY=today` (predeterminada) | Consulta hoy según `APP_TIMEZONE`. Cumple la lectura literal de “recomendaciones del día”. |
| `API_DATE_POLICY=latest` | Usa la última fecha cargada no posterior a hoy, por advertiser para recomendaciones/historial y global para estadísticas. Permite conservar el criterio de D16, excluyendo fechas futuras. |

La fecha utilizada siempre aparece en la respuesta. En `latest`, si el advertiser tiene una fecha reciente con un solo modelo, el otro modelo devuelve 404; no se mezclan fechas distintas dentro de ese advertiser. Si no hay fecha cargada, se usa hoy para devolver la respuesta vacía o 404 correspondiente.

El historial incluye solamente días y modelos con filas. No rellena días faltantes ni garantiza siete fechas con datos. `today` no sustituye silenciosamente recomendaciones ausentes por otras viejas. En `latest`, la fecha puede ser antigua; revisar la fecha devuelta y el estado del pipeline.

## Estadísticas y errores

`advertiser_count` cuenta advertisers con recomendaciones en la fecha consultada, no todos los advertisers activos del sistema: esa lista no está en esta tabla. `by_model` informa advertisers y filas por modelo. `model_overlap` contiene sólo advertisers que tienen ambos modelos ese día, con tamaño de intersección, unión y Jaccard = intersección/unión. La coincidencia compara productos, sin considerar cambios de posición.

Sin recomendaciones para una combinación advertiser/modelo/fecha: HTTP 404. Modelo o fecha inválidos: 422. Historial vacío: 200 con `days: []`. Estadísticas sin filas: 200 con conteos cero. Conexión, credenciales, permisos o tabla incompatibles: 503 con mensaje genérico, sin devolver credenciales ni SQL interno.

## Contrato y configuración

Se lee la tabla existente `public.recommendations(date, advertiser_id, model, rank, product_id, score)`. Los campos se documentan con precisión en `INTEGRACION.md`. `DB_SCHEMA` y `DB_TABLE` permiten seleccionar otra ubicación con las mismas columnas; no hacen migraciones ni cambian los nombres de columnas.

| Variable | Uso |
|---|---|
| `PG_HOST`, `PG_PORT`, `PG_DB`, `PG_USER`, `PG_PASSWORD` | Mismos nombres del ZIP de compañeros. Puerto predeterminado 5432. |
| `PG_SSLMODE` | `disable` para Postgres local sin TLS; `require` en RDS como mínimo. Si se omite, se usa `require`. |
| `PG_SSLROOTCERT` | Ruta al certificado CA cuando se usa `verify-full`. |
| `DB_SCHEMA`, `DB_TABLE` | Predeterminados: `public`, `recommendations`. |
| `APP_TIMEZONE` | Predeterminado: `America/Buenos_Aires`. Acordarlo con Airflow. |
| `API_DATE_POLICY` | `today` o `latest`. Predeterminado: `today`. |
| `DB_CONNECT_TIMEOUT`, `DB_STATEMENT_TIMEOUT_MS` | Predeterminados: 5 segundos para conectar y 5000 ms por sentencia. |

Cada consulta abre una conexión, trabaja en una transacción de sólo lectura y cierra la conexión al terminar. Los valores se parametrizan y los nombres de tabla/esquema se componen con `psycopg2.sql.Identifier`. Para el volumen del TP esta solución mantiene el código simple; no incluye caché ni un pool persistente.

## Docker y AWS

```bash
docker build --platform linux/amd64 -t adtech-api:tp2 .
docker run --rm --env-file .env -p 8000:8000 adtech-api:tp2
```

Dentro de Docker, `localhost` es el propio contenedor. Usar el nombre `db` si API y PostgreSQL comparten una red Compose, o el endpoint RDS cuando corresponda. Para PostgreSQL instalado en el host, usar una dirección accesible desde Docker; en Linux puede requerir `--add-host=host.docker.internal:host-gateway` y `PG_HOST=host.docker.internal`.

La imagen usa Python 3.12, Uvicorn en `0.0.0.0:8000` y usuario sin privilegios. Las instrucciones para ECR y ECS Express Mode están en `DEPLOY_AWS.md`. Crear la imagen no despliega el servicio.

## Pruebas

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

La prueba real de PostgreSQL requiere `TEST_POSTGRES_DSN` explícito. Crea un esquema aleatorio y lo elimina al terminar: ejecutar únicamente contra una base descartable de pruebas, no contra la base compartida del TP.

```bash
TEST_POSTGRES_DSN='host=localhost port=5432 dbname=adtech_test user=test password=test sslmode=disable' python -m pytest -q
```

Ver `VALIDACION.md` para distinguir lo que se ejecutó durante esta entrega de lo que requiere el entorno AWS del grupo.

## Archivos

`app/main.py` define las rutas; `repository.py` contiene SQL; `db.py` maneja conexiones; `config.py` lee configuración; `service.py` arma respuestas y estadísticas; `schemas.py` valida las respuestas. `tests/` contiene pruebas de comportamiento e integración. Para incorporar esta carpeta después, seguir `INTEGRACION.md`.
