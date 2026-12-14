# Cómo conectar la parte 2 con el ZIP del grupo

Revisión realizada sobre `tp-mlops.zip` recibido el 11/12/2026. El código entregado es una reconstrucción de la API basada en el enunciado y en ese ZIP. El chat compartido no permitió recuperar sus archivos. No se modificaron ni integraron las carpetas de tus compañeros y no se desplegó nada en AWS.

## Estado de las partes

| Parte | Lo que contiene el ZIP | Lo que falta verificar o completar |
|---|---|---|
| 1: pipeline | DAG Airflow, filtrado, TopCTR, TopProduct, escritura en PostgreSQL y lectura/escritura S3 o local. | Ejecución nocturna en EC2, datos en S3, versión/configuración de Airflow, fecha y zona horaria, carga real del historial. |
| 2: API | Las tres rutas de `api/app/main.py` terminan en HTTP 501. `api/app/db.py` contiene consultas propuestas. | Reemplazar la carpeta API cuando decidan integrar; configurar conexión, probar y desplegar en ECS Express Mode. El paquete entregado completa las tres rutas. |
| 3: base | `db/schema.sql` define la tabla; `db/init_db.py` contempla bases `adtech` y `airflow`; el writer usa psycopg2. | Confirmar ejecución contra RDS, credenciales, permisos y conectividad desde EC2 y ECS. |

El ZIP no permite saber qué recursos ya están creados o funcionando en la cuenta AWS. Los puntos de infraestructura de esta guía son verificaciones pendientes, no afirmaciones de que no hayan hecho el trabajo.

## Contrato exacto que ya pueden compartir

La API entregada usa directamente el esquema de `db/schema.sql`; no necesita una tabla nueva ni una migración.

| Columna | Tipo del ZIP | Significado para la API |
|---|---|---|
| `date` | `DATE NOT NULL` | Fecha de las recomendaciones; el pipeline actual escribe `ds`. |
| `advertiser_id` | `TEXT NOT NULL` | Identificador exacto del advertiser. |
| `model` | `TEXT NOT NULL` | `top_ctr` o `top_product`. |
| `rank` | `SMALLINT NOT NULL` | Posición de 1 a 20; la API ordena por este campo. |
| `product_id` | `TEXT NOT NULL` | Producto recomendado. |
| `score` | `DOUBLE PRECISION`, admite NULL | CTR o cantidad de vistas según el modelo. |

La clave primaria existente es `(date, advertiser_id, model, rank)`. El pipeline ya agrupa por producto; una restricción adicional de unicidad por producto sería una mejora opcional, no una condición para conectar esta API.

No hay llamada HTTP desde Airflow hacia FastAPI: `DBWriting` escribe en RDS y la API consulta RDS. Tampoco hace falta que la API lea S3, importe el DAG o ejecute los modelos.

## Pasos para integrarla después

1. Guardar una copia o commit del repositorio del grupo. Sustituir **solamente el contenido de `tp-mlops/api/`** por el contenido de esta carpeta. `Dockerfile`, `requirements.txt` y `app/` deben quedar directamente dentro de `api/`, sin otra carpeta intermedia.
2. Conservar `pipeline/`, `db/` y `data/` del grupo. La API no ejecuta `db/init_db.py`; la persona encargada de la base debe haber creado el esquema.
3. Configurar las mismas variables `PG_HOST`, `PG_PORT`, `PG_DB`, `PG_USER`, `PG_PASSWORD`. Para RDS usar su endpoint como host y `adtech` como base de recomendaciones, no `airflow`. La API puede usar un usuario propio con `CONNECT`, `USAGE` del esquema y `SELECT` de la tabla; no necesita permisos de escritura.
4. En el Compose del grupo, agregar `PG_SSLMODE: disable` dentro de `services.api.environment` para el Postgres local. El Compose actual ya tiene `PG_HOST: db` y las credenciales locales. En RDS configurar `PG_SSLMODE=require` o `verify-full` con CA; no copiar allí `disable`.
5. Acordar la política de fechas que se describe abajo y añadir `APP_TIMEZONE` y `API_DATE_POLICY` al entorno que corresponda. El `.env` de Compose no se inyecta automáticamente al contenedor: usar `environment` o `env_file` explícitamente.
6. Reconstruir el servicio de API y esperar que PostgreSQL esté listo. `depends_on` del Compose original no espera que la base acepte conexiones; una respuesta 503 durante su arranque no implica que el código esté mal. Una vez lista, las siguientes consultas vuelven a intentar conectar.
7. Cargar al menos una fecha y luego siete días para probar el historial. Validar `/ready`, los dos modelos, `/stats/` y `/history/`; recién entonces desplegar la imagen en ECS Express Mode.

Desde la raíz del repositorio, después de copiar la API y ajustar la configuración local:

```bash
docker compose up -d --build
curl http://localhost:8000/ready
```

Para cargar datos utilizando **el código que ya está en el ZIP**, en una terminal con Python y sus dependencias:

```bash
# Desde tp-mlops/, usar el .env LOCAL del grupo, con PG_HOST=localhost.
# Esto carga variables en esta terminal; no conecta por sí solo ni modifica datos.
set -a
source .env
set +a

python -m pip install -r pipeline/requirements.txt
python data/generate_data.py
cd pipeline
DATA_ROOT=../data/local python run_local.py 2026-12-11
```

Omitir `--no-db`: el comando del README original que lo incluye sólo calcula archivos y deja la base sin recomendaciones. Repetir el último comando para las fechas 05/12 a 10/12 si se quiere la ventana completa que termina el 11/12. Estos comandos son instrucciones para una prueba local posterior; no se ejecutaron contra el proyecto ni contra RDS durante esta entrega.

## La fecha es el principal acuerdo pendiente

La decisión D16 del grupo toma la última fecha cargada por advertiser. El enunciado dice “del día”. La API ofrece:

- `API_DATE_POLICY=today`: opción predeterminada, consulta el día actual según `APP_TIMEZONE`.
- `API_DATE_POLICY=latest`: conserva el criterio de D16, pero limita la búsqueda a fechas no futuras. Recomendaciones e historial usan la última fecha por advertiser; estadísticas usan la última global.
- `?as_of=2026-12-11`: consulta explícita para pruebas, independiente de la política.

Documentar la opción elegida en la bitácora. Si usan `today`, reemplaza el criterio de D16; si usan `latest`, no afirmar que una respuesta vieja corresponde a hoy: la fecha siempre se devuelve en el JSON. El dataset llega hasta el 19/12/2026 y la corrección indicada en el enunciado es el 17/12, por lo que sí hay datos sintéticos para esa fecha.

El DAG usa `airflow.sdk`, propio de Airflow 3. Tiene `start_date` sin zona horaria explícita. El significado de `ds` depende del timetable y de la configuración de Airflow: no asumir automáticamente “hoy” o “ayer”. Verificar la fecha de una corrida y alinear la zona horaria con la API. En la demo se pueden procesar los logs sintéticos de hoy porque ya existen; con eventos reales convendría separar el día de los logs del día para el que se publican las recomendaciones.

## Ajustes y verificaciones del punto 1

- Usar `data/generate_data.py` del grupo o renombrar los archivos del notebook. El notebook escribe `advertiser_ids`, `product_views` y `ads_views`; el pipeline espera esos nombres con `.csv` bajo `raw/`.
- En EC2, configurar `DATA_ROOT=s3://NOMBRE_DEL_BUCKET` y acceso de lectura/escritura a ese bucket. Las salidas intermedias ya están previstas en `filtered/{ds}/` y `models/{ds}/`.
- Fijar una versión de Airflow 3 y sus constraints; `pipeline/requirements.txt` remite a `infra/ec2_airflow.md`, que no está incluido en el ZIP. Completar esa guía y comprobar la configuración de la base de metadatos PostgreSQL.
- Confirmar una corrida completa y su publicación en RDS. `DBWriting` ya borra e inserta únicamente la fecha procesada en una transacción: conserva otros días y evita duplicación al repetir una fecha. No hace falta reescribirlo para conectar la API.
- Conservar al menos siete días y confirmar que las corridas automáticas continúan. `catchup=True` está configurado, pero su sola presencia no prueba que ya se haya cargado el historial.

## Ajustes y verificaciones del punto 3 y AWS

- Ejecutar/verificar la inicialización del esquema desde un equipo con acceso a RDS. Mantener separadas la base de recomendaciones y la de metadatos de Airflow.
- En el security group de RDS, permitir TCP 5432 desde el SG de EC2 y desde el SG de las tareas ECS. La base puede seguir siendo privada; el ZIP ya propone ese diseño.
- Verificar que ECS y EC2 tengan rutas de red hacia RDS y configurar el secreto de contraseña en ECS. La API no necesita claves de acceso AWS para leer PostgreSQL mediante usuario/contraseña.
- Construir/subir la imagen a ECR y crear el servicio ECS Express Mode. Usar puerto 8000 y health check `/health`; probar `/ready` aparte para comprobar la base. Ver `DEPLOY_AWS.md`.
- Completar el repositorio y el informe con decisiones, pruebas y dificultades; coordinar la disponibilidad de servicios con el corrector. El despliegue y la conexión real a la cuenta del grupo no se hicieron en esta tarea.

## Criterio de prueba conjunta

Para una fecha y advertiser conocidos: comparar en PostgreSQL el orden por `rank` con el JSON de ambos modelos; comprobar la ventana exacta de siete días; repetir el pipeline para una fecha y verificar que no se duplican filas; probar un advertiser inexistente y una base inaccesible. Si `ready` funciona pero las rutas devuelven vacío, revisar primero la fecha y si se corrió el pipeline sin `--no-db`.

La API implementa estadísticas de cantidad y coincidencia, suficientes como elección propia del punto 2. No incorporé la consulta opcional original de “más cambiantes”: interpreta algunos huecos del historial como cambios completos. No es necesaria para cumplir el enunciado.

Referencia sobre fechas de Airflow: https://airflow.apache.org/docs/apache-airflow/stable/authoring-and-scheduling/timetable.html
