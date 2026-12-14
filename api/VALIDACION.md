# Validación de la entrega

Fecha: 11/12/2026.

Resultado de la suite: **26 pruebas aprobadas, 5 subtests aprobados, sin pruebas omitidas**. Se ejecutó con Python 3.14.4, FastAPI 0.167.0, Pydantic 2.14.4, psycopg2 2.9.13, HTTPX 0.29.0 y pytest 9.2.0.

Se levantó una instancia temporal y aislada de PostgreSQL 18.6. La suite creó esquemas de prueba, ejecutó las consultas reales de la API y los eliminó al finalizar. El servidor temporal se apagó. No se accedió ni se escribieron datos en la RDS del grupo.

Se comprobaron:

- Las tres rutas requeridas, aliases de modelos, respuestas JSON y códigos de error.
- Orden por ranking, aislamiento por advertiser/modelo y fecha explícita.
- Política `today`, selección `latest` y exclusión de fechas futuras en la selección automática.
- Ventana de siete días calendario: inclusión de fecha−6, exclusión de fecha−7 y de fechas posteriores.
- Conteos, coincidencia de productos y Jaccard con datos de PostgreSQL.
- Consulta parametrizada ante un identificador con contenido parecido a una inyección SQL.
- Transacciones de sólo lectura: un intento de escritura en la conexión de la API fue rechazado por PostgreSQL.
- Cierre de conexiones y manejo de errores sin exponer credenciales.

La suite emitió un aviso de deprecación de Starlette sobre el uso de HTTPX en TestClient; no produjo fallos y afecta al cliente de pruebas, no al servidor Uvicorn de la aplicación.

## Límites de esta verificación

- No había Docker disponible: no se construyó ni ejecutó la imagen `python:3.12-slim-bookworm`. El código sí se importó, se generó OpenAPI y se probó vía ASGI/TestClient. La ejecución exacta sobre Python 3.12 dentro de la imagen queda pendiente.
- La PostgreSQL temporal fue versión 18.6; no se probó la instancia RDS real ni el Postgres 16 del Compose del grupo.
- No se ejecutó el pipeline de compañeros ni Airflow y no se verificó su despliegue en EC2/S3. La revisión de esos puntos se basó en el código del ZIP.
- No se crearon recursos AWS, imágenes ECR ni un servicio ECS. La conectividad, IAM, secretos y configuración de despliegue deben validarse en la cuenta del grupo.

Las pruebas PostgreSQL incluidas pueden repetirse con `TEST_POSTGRES_DSN` apuntando a una base descartable. Sin esa variable, esas dos pruebas se omiten de forma explícita; el resto puede ejecutarse sin base.
