# Decisiones y problemas

Bitácora para el informe final. Dos secciones:

1. **Decisiones**: cosas que el enunciado deja abiertas y cómo las resolvimos.
2. **Problemas**: errores con las herramientas (Airflow, Docker, AWS, etc.) y cómo se solucionaron.

Formato: agregar entradas al final de cada sección, con fecha. Si una decisión cambia,
no borrarla: marcarla como reemplazada y agregar la nueva.

---

## 1. Decisiones

### D1 — Estructura del repo y "contratos" entre partes (2026-12-10)
**Enunciado:** no dice cómo organizar el código.
**Decisión:** carpetas `pipeline/`, `api/`, `db/`, `data/`, `infra/`, una por integrante.
Las partes solo se comunican por tres contratos definidos en el README: el esquema de la
tabla (`db/schema.sql`), los paths de archivos en S3 y las variables de entorno (`PG_*`, `DATA_ROOT`).
**Por qué:** permite trabajar en paralelo sin depender de que otra parte esté terminada.

### D2 — Esquema de la base (2026-12-10)
**Enunciado:** no especifica cómo guardar las recomendaciones.
**Decisión:** una sola tabla `recommendations(date, advertiser_id, model, rank, product_id, score)`,
una fila por producto recomendado, PK `(date, advertiser_id, model, rank)`, índice por `(advertiser_id, date)`.
**Por qué:** guardar la fecha permite `/history/` (últimos 7 días) y comparar días en `/stats/`;
el índice cubre las consultas de la API, que siempre filtran por advertiser.

### D3 — Nombres de los modelos (2026-12-10)
**Enunciado:** la URL es `/recommendations/<ADV>/<Modelo>` sin fijar los valores.
**Decisión:** en la base se guarda `top_ctr` / `top_product`; la API acepta también `TopCTR` / `TopProduct`
(sin distinguir mayúsculas).

### D4 — Ventana de datos de los modelos (2026-12-10)
**Enunciado:** "limpiar los logs del día"; no dice si los modelos usan solo ese día.
**Decisión:** cada corrida usa solo los logs de su fecha (`date == ds`).
**Consecuencia:** con ~1% de clicks, cada advertiser tiene ~1 producto con CTR > 0 por día
(ver P6). Alternativa considerada: ventana móvil de N días o suavizado del CTR. Pendiente de revisar.

### D5 — Desempates en TopCTR y TopProduct (2026-12-10)
**Enunciado:** no menciona empates.
**Decisión:** TopCTR ordena por CTR, después por cantidad de impresiones, después por `product_id`.
TopProduct ordena por vistas, después por `product_id`. Orden estable para que re-correr un día dé el mismo resultado.
**Por qué impresiones:** entre dos productos con el mismo CTR, el que tiene más impresiones tiene un CTR más confiable.

### D6 — Clicks sin impresiones (2026-12-10)
**Problema en los datos:** los eventos se generan independientes, así que un producto puede tener
un click y ninguna impresión en el día → CTR infinito.
**Decisión:** TopCTR descarta los productos con 0 impresiones ese día.

### D7 — DBWriting idempotente (2026-12-10) — *el borrado por (fecha, modelo) fue reemplazado por D15*
**Decisión:** para cada (fecha, modelo) se borran las filas existentes y se insertan las nuevas,
todo en una transacción.
**Por qué:** Airflow puede re-correr una tarea (retries, backfill, clear manual); así no se duplican filas
y, si algo falla a mitad de camino, la base no queda a medio escribir.

### D8 — Configuración del DAG (2026-12-10)
**Decisión:** `@daily`, `start_date = 2026-11-15` (primer día de los datos), `catchup=True`, `max_active_runs=1`.
**Por qué:** catchup llena los días anteriores, así `/history/` tiene 7 días desde el principio;
una corrida a la vez para no quedarnos sin RAM en la t2.small.

### D9 — Fechas en Airflow 3 (2026-12-10)
**Observación:** en Airflow 3, la corrida `@daily` que arranca a las 00:00 del día X tiene `ds = X`
(en Airflow 2 era X-1). Con estos datos sintéticos todas las fechas existen de antemano, así que no cambia nada.
En un sistema real convendría procesar el día anterior.

### D10 — `psycopg2-binary` en vez de `psycopg2` (2026-12-10)
**Enunciado:** pide usar la librería psycopg2.
**Decisión:** instalamos el paquete `psycopg2-binary`: es la misma librería (`import psycopg2`)
pero ya compilada, así no hace falta instalar compiladores ni `libpq-dev` en la imagen `slim` ni en EC2.

### D11 — Datos de prueba como script (2026-12-10)
**Decisión:** el notebook de la cátedra se pasó a `data/generate_data.py` con la misma semilla (mismos datos),
escribiendo archivos con extensión `.csv`.
**Por qué:** se puede correr sin Jupyter y cualquiera del grupo regenera los mismos datos.

### D12 — Desarrollo local sin AWS (2026-12-10)
**Decisión:** `DATA_ROOT` puede ser una carpeta local o `s3://bucket` (pandas + s3fs leen ambos),
y `docker-compose.yml` levanta Postgres con el esquema + la API.
**Por qué:** se puede programar y probar todo sin gastar en AWS; en el deploy solo cambian las variables de entorno.

### D13 — Código de la base en dos archivos (2026-12-10) — *el lado de lectura cambió con D19*
**Enunciado:** pide psycopg2 para escribir y leer, sin decir cómo organizarlo.
**Decisión:** la escritura vive en `pipeline/dags/adtech/db.py` (`replace_recommendations`) y la lectura en
`api/app/db.py` (`get_recommendations`, `get_history`). Lo único compartido sigue siendo `db/schema.sql` y las variables `PG_*`.
**Por qué:** cada parte se despliega sola (la imagen de la API se construye solo con `api/`, Airflow solo ve `pipeline/dags/`).
**Alternativa descartada:** un paquete común en `db/`; obligaba a construir la imagen desde la raíz y tocar el path de Airflow.
**Costo:** la función de conexión (8 líneas) está repetida en los dos archivos.

### D14 — Las funciones de lectura devuelven listas de dicts (2026-12-10) — *reemplazada por D19*
**Decisión:** `get_recommendations` y `get_history` devuelven `[]` si no hay datos, en vez de lanzar un error.
**Por qué:** la base no sabe de HTTP; la API decide si una lista vacía es un 404.

### D15 — DBWriting borra por fecha completa (2026-12-10) — *reemplaza parte de D7*
**Decisión:** la tarea junta las filas de los dos modelos y, en una transacción, borra todas las filas de la fecha e inserta las nuevas.
**Por qué:** los dos modelos se escriben siempre juntos; es más simple y sigue siendo idempotente.
**Verificado:** re-correr un día deja 800 filas (no 1600); una fila inválida hace rollback y deja intactas las anteriores.

### D16 — "Del día" y "últimos 7 días" respecto del último día cargado (2026-12-10) — *se mantiene; ver D21*
**Enunciado:** `/recommendations/` pide "las recomendaciones del día" y `/history/` "los últimos 7 días".
**Decisión:** ambas se calculan desde la última fecha que hay en la base para ese advertiser, no desde `current_date`.
**Por qué:** si el pipeline todavía no corrió hoy o falló una noche, la API devuelve lo más reciente en vez de una respuesta vacía.
Además los datos sintéticos tienen fechas fijas (15/11 al 19/12), que no coinciden con el día de la corrección.

### D17 — RDS privada, conectada a la EC2, como en la clase (2026-12-10)
**Enunciado:** "sobre el deploy no hay mayores restricciones".
**Decisión:** seguimos las diapositivas de la clase ("4. Mundo Cloud"): región us-east-2, *full configuration*, Free tier,
Single-AZ, `db.t4g.micro`, backups apagados y **Public access = No** usando *Connect to an EC2 compute resource*.
La API (ECS) entra agregando su security group como origen del puerto 5432.
**Por qué:** es la opción que la cátedra recomienda; una base pública, aunque tenga contraseña, no se usa en producción.
**Consecuencia:** la EC2 tiene que existir antes que la base, y todo lo que habla con RDS corre en EC2 o ECS, no en nuestras máquinas.

### D18 — `db/init_db.py` en vez de `psql` (2026-12-10)
**Decisión:** un script de Python (psycopg2) crea las bases `adtech` y `airflow` si no existen y la tabla de `schema.sql`.
Se puede correr más de una vez sin romper nada.
**Por qué:** como RDS no es pública (D17), la base se inicializa desde la EC2, que ya tiene Python y psycopg2 para Airflow;
así no hace falta instalar el cliente `psql`.

### D19 — Se integra la API de la parte 2 (2026-12-14) — *reemplaza D14 y el lado de lectura de D13*
**Decisión:** la carpeta `api/` se reemplazó por la entrega de la parte 2. La lectura ya no está en `api/app/db.py`:
`repository.py` tiene el SQL, `db.py` abre y cierra las conexiones (de solo lectura), `service.py` arma las respuestas
y `main.py` define las rutas. Incluye tests (`api/tests/`).
**Qué no cambió:** el esquema (`db/schema.sql`), la escritura del pipeline y las variables `PG_*`. La API lee la tabla tal cual.
**Verificado:** los 26 tests pasan contra el Postgres 16 local, y sobre los datos reales del pipeline (24/11 al 2/12)
la API devuelve las mismas recomendaciones, el mismo historial de 7 días (280 filas) y la misma coincidencia entre
modelos que las consultas anteriores.

### D20 — Contenido de `/stats/` (2026-12-14)
**Enunciado:** "proponer estadísticas"; no dice cuáles.
**Decisión:** para el último día: cantidad de advertisers y de filas, por modelo, y para cada advertiser cuántos productos
recomiendan los dos modelos (en común, unión y Jaccard = en común / unión).
**Por qué:** muestra si los dos modelos recomiendan cosas distintas, que es lo interesante de tener dos.
**Descartada:** "advertisers que más cambian día a día". Con días faltantes en el historial cuenta todo el día como cambio.

### D21 — Fecha que usa la API: `API_DATE_POLICY=latest` (2026-12-14)
**Contexto:** la API de la parte 2 permite elegir por variable de entorno: `today` (el día de calendario según
`APP_TIMEZONE`) o `latest` (el último día cargado que no sea futuro, que es lo de D16).
**Decisión:** `latest`, en el `docker-compose.yml`, el `.env.example` y las variables de ECS.
**Por qué:** si una corrida del DAG falla o todavía no corrió, `today` devuelve 404; `latest` responde con el último día
y la fecha va en el JSON. Para probar un día puntual está `?as_of=YYYY-MM-DD`.
**Se cambia** poniendo `API_DATE_POLICY=today`, sin tocar código.

### D22 — SSL entre la API y la base (2026-12-14)
**Decisión:** la API usa `PG_SSLMODE=require` en ECS (RDS acepta conexiones cifradas) y `disable` en local,
porque el Postgres de Docker y el de conda no tienen SSL. El pipeline no fija `sslmode`: psycopg2 usa `prefer`,
que cifra si el servidor lo permite, así que con RDS también va cifrado.

### D23 — Puertos de la EC2 abiertos a cualquier IP (2026-12-14)
**Decisión:** en el security group de la EC2, SSH (22) y la interfaz de Airflow (8080) aceptan conexiones desde
**Anywhere** (`0.0.0.0/0`), como en la diapositiva de la clase.
**Por qué:** el profesor tiene que poder entrar a Airflow para corregir, y los integrantes se conectan desde redes distintas.
Con "My IP" habría que agregar la IP de cada uno.
**Riesgo y cómo se cubre:** SSH igual exige el `.pem`; Airflow queda protegido solo por usuario y contraseña, así que se usa
una contraseña fuerte. RDS sigue privada (D17): desde internet no se llega a la base.

### D24 — Configuración del servicio de la API en ECS Express Mode (2026-12-14)
**Decisión:** imagen construida en la EC2 (x86, igual que ECS) y subida a ECR (`grupo-6-2026-api:v1`); servicio
`grupo-6-2026-api` con puerto 8000, health check `/health`, **0.25 vCPU / 0.5 GB** y **1 tarea como máximo**.
Roles `ecsTaskExecutionRole` y `ecsInfrastructureRoleForExpressServices`, que ya existían en la cuenta.
**Por qué:** la API solo hace consultas chicas; los valores por defecto (1 vCPU / 2 GB, hasta 20 tareas) cuestan varias
veces más y cada tarea extra abre conexiones a una base `db.t4g.micro`.
**Contraseña:** `PG_PASSWORD` va como variable de entorno del servicio, como en la clase. Lo más seguro sería
Secrets Manager (ver `api/DEPLOY_AWS.md`), pero no hacía falta para el TP y el usuario del grupo tiene permisos limitados.

### Pendientes
- [x] Contenido de `/stats/` (D20).
- [x] `/history/`: desde la última fecha cargada (D16, D21).
- [ ] ¿Ventana móvil o suavizado para TopCTR? (ver D4 y P16)

---

## 2. Problemas

### P1 — Instalar Docker Desktop con Homebrew pide sudo (2026-12-10)
**Error:** `sudo: a terminal is required to read the password` al correr `brew install --cask docker`
desde Claude Code (también con el prefijo `!`).
**Causa:** el instalador necesita crear `/usr/local/bin` con sudo y esa terminal no permite ingresar la contraseña.
**Solución:** correr el comando en Terminal.app.

### P2 — Docker instalado pero no responde (2026-12-10)
**Error:** `failed to connect to the docker API at unix:///var/run/docker.sock`.
**Causa:** el motor de Docker corre dentro de Docker Desktop, que no estaba abierto.
**Solución:** abrir Docker.app (`open -a Docker`) y esperar a que arranque.

### P3 — Python del sistema es 3.9 (2026-12-10)
**Problema:** macOS trae Python 3.9 sin pandas; la imagen de la API usa 3.12.
**Solución:** `uv python install 3.12` y un entorno virtual del proyecto (`uv venv --python 3.12`).

### P4 — Airflow ejecutaba el script de prueba local (2026-12-10)
**Error:** al cargar el DAG, Airflow mostraba `Error loading DAG from adtech/run_local.py:
invalid input syntax for type date: "dags"` y creaba carpetas `filtered/dags/`.
**Causa:** Airflow importa todos los `.py` de la carpeta `dags/` que mencionan "airflow" y "dag".
`run_local.py` estaba ahí y corría el pipeline entero al ser importado, con `sys.argv[1] = "dags"`.
**Solución:** mover `run_local.py` fuera de `dags/` (a `pipeline/`) y poner el código bajo `if __name__ == "__main__":`.

### P5 — `MissingGreenlet` al probar el DAG localmente (2026-12-10)
**Error:** `sqlalchemy.exc.MissingGreenlet: greenlet_spawn has not been called` al terminar `airflow dags test`.
**Causa:** aparece al cerrar la conexión con la base SQLite que Airflow usa por defecto; las corridas igual terminan en `success`.
**Solución:** ninguna necesaria; en EC2 Airflow usa Postgres (RDS) como pide el enunciado.

### P6 — TopCTR con casi todos los CTR en 0 (2026-12-10)
**Observación:** con un solo día de logs (~115 eventos de ads por advertiser, repartidos en 100 productos,
~1% clicks), en cada advertiser casi solo el primer puesto tiene CTR > 0; el resto del top 20 sale de los desempates.
**Respuesta:** desempate por impresiones (D5). Ver D4 para posibles mejoras.

### P7 — `gh` (GitHub CLI) no instalado; el login es interactivo (2026-12-10)
**Solución:** `brew install gh`; `gh auth login` hay que correrlo en Terminal.app (igual que P1).

### P8 — Las conexiones de la API no se cerraban (2026-12-10)
**Problema:** el `query` original hacía `with get_conn() as conn:`. En psycopg2 ese `with` confirma o deshace la
transacción, pero **no cierra la conexión**: cada request dejaba una conexión abierta.
**Por qué importa:** RDS free tier acepta pocas conexiones simultáneas; con tráfico la API terminaría rechazada por la base.
**Solución:** envolver la conexión en `contextlib.closing(...)`, en la API y en el pipeline.

### P9 — Sin Docker en la máquina Linux de un integrante (2026-12-10)
**Problema:** el `docker-compose.yml` no se podía usar para levantar Postgres en local.
**Solución:** un entorno conda con PostgreSQL 16, psycopg2 y pandas (`conda create -n tp-mlops -c conda-forge python=3.12 postgresql=16 psycopg2 pandas`)
y un servidor local con `initdb -D .pgdata` + `pg_ctl -D .pgdata start` (`.pgdata/` está en `.gitignore`).
**Detalle:** `conda run -n tp-mlops python` usaba otro Python; hay que activar el entorno o llamar al binario del entorno directamente.

### P10 — La API nueva no conectaba al Postgres local (2026-12-14)
**Causa:** la API pide SSL por defecto (`PG_SSLMODE=require`) y el Postgres local no tiene SSL.
**Solución:** `PG_SSLMODE: disable` en el servicio `api` del `docker-compose.yml` y en el `.env.example` (ver D22).
Además se agregó un `healthcheck` a la base y `depends_on: condition: service_healthy`, porque `depends_on` solo
espera a que arranque el contenedor, no a que Postgres acepte conexiones.

### P11 — La consola de RDS ya no dice "Free tier" (2026-12-14)
**Problema:** al crear la base, *Templates* ofrecía *Production*, *Dev/Test* y *Sandbox*; venía marcada *Production*,
la más cara. La diapositiva de la clase muestra *Free tier*.
**Solución:** elegir **Sandbox**, que tiene la misma descripción que el antiguo *Free tier*, y revisar después que queden
Single-AZ y `db.t4g.micro`.

### P12 — Errores de permisos en la cuenta compartida (2026-12-14)
**Problema:** el usuario IAM del grupo (`grupo-6-2026`) tiene permisos limitados. La consola mostró errores rojos:
- EC2: *not authorized to perform compute-optimizer:GetEnrollmentStatus*. Es un servicio opcional que sugiere tamaños;
  no afecta a la instancia y se ignora.
- RDS, sección Monitoring: *not authorized to perform kms:ListAliases*. Aparece al tildar
  *Collect detailed database and per-query metrics*, que cifra esas métricas con una clave KMS.
**Solución:** destildar esa opción (no hace falta para el TP) y crear la base sin cifrado ni métricas detalladas.
**Pendiente:** el rol IAM para que la EC2 lea S3 puede chocar con la misma falta de permisos al crearlo.

### P13 — La EC2 no tiene credenciales para S3 (2026-12-14)
**Problema:** el pipeline corre en la EC2 y necesita leer y escribir el bucket `grupo-6-2026-adtech`. Las dos formas
de darle permiso fallaron por falta de permisos del usuario del grupo:
- crear un rol IAM para la instancia: `not authorized to perform iam:CreateRole`;
- crear una access key propia: `not authorized to perform iam:CreateAccessKey`.
El usuario ya tiene una access key creada por la cátedra, pero AWS solo muestra el secreto al crearla.
**Solución elegida:** la de la clase ("4. Mundo Cloud", boto3 / aws cli): cargar esa access key con `aws configure`
en la EC2 (aws cli instalada con `snap`, no con pip, para no chocar con las versiones que usa s3fs). pandas, s3fs y boto3
la leen solos de `~/.aws/`, sin claves en el código.
**Estado:** resuelto. El profesor nos pasó el secreto de esa access key y se cargó en la EC2 con `aws configure`.
Al terminar la corrección hay que avisar a la cátedra o desactivarla, porque queda guardada en `~/.aws/credentials` de la EC2.

### P14 — La API desplegada respondía 503 (2026-12-14)
**Problema:** `/health` respondía bien pero `/ready` y las rutas de datos daban 503 (*Base de datos no disponible*).
**Causa:** RDS solo aceptaba conexiones desde la EC2 (regla creada por *Connect to an EC2 compute resource*).
**Solución:** en el security group de RDS (`rds-ec2-17`) se agregó una regla PostgreSQL 5432 cuyo origen es el security
group de las tareas de ECS (`default-grupo-6-2026-api-…`). Se aplica al instante, sin redeploy.
**Detalle:** el servicio tiene dos security groups. El del balanceador recibe las visitas de internet; el de las tareas
es el que habla con RDS, y es el que va en la regla.

### P15 — `/stats` y `/history/<ADV>` sin barra final no respondían en ECS (2026-12-14)
**Problema:** sin la `/` final, FastAPI redirige (307) a la ruta con barra, pero la redirección apuntaba a
`http://…on.aws/stats/`. El balanceador de ECS Express solo atiende HTTPS, así que el navegador o `curl -L` quedaban
esperando hasta el timeout. Con la barra (`/stats/`) andaba bien.
**Causa:** el balanceador termina HTTPS y le pasa la request a uvicorn por HTTP, avisando el esquema original en el
header `X-Forwarded-Proto: https`. uvicorn solo confía en ese header si viene de `127.0.0.1`; como viene del
balanceador, lo ignora y arma la redirección con `http://`.
**Solución:** en el `CMD` del `Dockerfile`, `--proxy-headers --forwarded-allow-ips "*"`. Es seguro porque al
contenedor solo le llega tráfico a través del balanceador. Probado en local con el header: la redirección queda en
`https://`. Se subió la imagen `v2` y se actualizó el servicio (ver `api/DEPLOY_AWS.md`); verificado en la URL pública
el 14/12: `/stats` redirige a `https://` y `/stats` y `/history/<ADV>` sin barra responden.

### P16 — Medición: TopCTR con un solo día de datos (2026-12-14)
**Observación (sobre los datos generados, del 8 al 14/12):** hay ~1,1 clicks por advertiser por día. El **31% de los
clicks** cae en productos sin impresiones ese día, y D6 los descarta. En promedio, menos de 1 producto del top 20
tiene CTR > 0; el resto del ranking sale del desempate por impresiones (D5), así que TopCTR termina siendo
"los productos más mostrados". Con una ventana de 7 días no se pierde ningún click y cada advertiser tiene ~8
productos con CTR > 0.
**Estado:** pendiente (D4). Cambiar la ventana obliga a re-correr el backfill. Queda explicado en el informe como limitación.

### Riesgos anticipados
- **Arquitectura de la imagen:** las Mac con Apple Silicon construyen imágenes ARM; ECS corre x86 → error
  `exec format error`. Construir con `docker build --platform linux/amd64` (o construir en EC2).
- **RAM de la t2.small (2 GB)** para Airflow 3 → agregar swap.
- ~~**Security groups:** RDS tiene que aceptar el puerto 5432 desde EC2 y desde el servicio de ECS.~~ Ocurrió: P14.
