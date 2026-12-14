# Informe — TP Final MLOps 2026 — Grupo 6

**Integrantes:** Luciana Skakovsky, Valentín Bonás, Juan Pablo Lebon

Sistema de recomendación de productos para una empresa de AdTech: un pipeline nocturno calcula dos modelos
(TopCTR y TopProduct) por advertiser y una API los sirve en tiempo real.

- **API:** https://gr-21a60ed503cd45d0bc8de86d2e4403ed.ecs.us-east-2.on.aws/docs
- **Airflow:** `http://<DNS público de la EC2>:8080` (se envía el día de la corrección, el DNS cambia al encender la instancia)
- **Repositorio:** https://github.com/Bony2002/Tp_grupo6_mlops

El detalle de cada decisión (D#) y cada problema (P#) está en `DECISIONES_Y_PROBLEMAS.md`.

## 1. Arquitectura

```
S3 (raw/) ──► Airflow en EC2: FiltrarDatos ──► TopCTR ─────┐
                                   │                       ├──► DBWriting ──► RDS PostgreSQL ──► API (FastAPI en ECS Express)
                                   └─────────► TopProduct ─┘
              resultados intermedios en S3: filtered/{fecha}/, models/{fecha}/
```

- **Datos:** los tres archivos del notebook de la cátedra, generados con la misma semilla por `data/generate_data.py`
  y subidos a `s3://grupo-6-2026-adtech/raw/`.
- **Base:** una tabla `recommendations(date, advertiser_id, model, rank, product_id, score)`, una fila por producto
  recomendado (D2). El pipeline escribe y la API solo lee, las dos partes con psycopg2.
- **Contratos:** las partes se comunican solo por el esquema de la tabla, los paths de S3 y variables de entorno, así
  cada integrante pudo trabajar y probar su parte por separado (D1, D12).

## 2. Pasos principales

1. **Desarrollo local.** Todo se programó y probó sin AWS: `DATA_ROOT` puede ser una carpeta local o un bucket, y
   `docker-compose.yml` levanta Postgres con el esquema y la API (D12). `pipeline/run_local.py` corre un día sin Airflow.
2. **Pipeline.** Cuatro tareas; cada una recibe la fecha de la corrida (`ds`):
   - *FiltrarDatos:* deja las filas del día de advertisers activos.
   - *TopCTR:* clicks / impresiones por producto; desempata por impresiones y después por `product_id` (D5);
     descarta productos con clicks y sin impresiones, que darían CTR infinito (D6).
   - *TopProduct:* productos más vistos.
   - *DBWriting:* borra el día e inserta los dos modelos en una transacción, así re-correr un día no duplica filas (D7, D15).
   - DAG `@daily` desde el 15/11 con `catchup=True` para llenar el historial, una corrida a la vez por la RAM de la EC2 (D8).
3. **RDS.** PostgreSQL `db.t4g.micro`, privada y conectada a la EC2, como en la clase (D17). Un script crea las bases
   `adtech` y `airflow` y la tabla (D18). Airflow usa la base `airflow` en lugar de SQLite.
4. **Airflow en EC2.** Airflow 3 con su base de metadatos en RDS, levantado con `-D` (api-server, scheduler,
   dag-processor). Lee y escribe S3 con la access key de la cátedra (P13).
5. **API.** FastAPI + uvicorn, en Docker. Rutas `/recommendations/<ADV>/<Modelo>`, `/history/<ADV>/` y `/stats/`,
   más `/health` y `/ready`. Acepta `top_ctr` o `TopCTR` (D3).
   Sin fecha explícita responde con el último día cargado (`API_DATE_POLICY=latest`). Así, si una corrida falla,
   la API sigue respondiendo con el día anterior. La fecha usada va en el JSON, y `?as_of=AAAA-MM-DD` pide un día
   puntual (D16, D21).
   `/stats/` informa advertisers y filas por modelo y cuánto coinciden los dos modelos por advertiser (Jaccard, D20).
6. **ECS Express Mode.** Imagen construida en la EC2 (x86) y subida a ECR; servicio con 0.25 vCPU / 0.5 GB y una
   tarea, porque los valores por defecto cuestan varias veces más (D24).

## 3. Verificación

En AWS, después de llenar el historial (14/12):

- 30 corridas del DAG, del 15/11 al 14/12, todas en *success*.
- 30 días en la tabla, con exactamente 800 filas cada uno (20 advertisers × 2 modelos × 20 productos),
  y 30 días de resultados intermedios en S3 (`filtered/` y `models/`).
- En la URL pública: `/ready` responde 200, `/recommendations/` devuelve 20 productos del 14/12, `/history/`
  devuelve 7 días y `/stats/` 20 advertisers y 800 filas. Un advertiser inexistente da 404 y un modelo inválido, 422.

En local:

- 26 tests de la API, incluidos dos contra un Postgres real.
- Re-correr un día deja 800 filas, no 1600; un día sin datos termina sin error.
- Los resultados que sirve la API coinciden con un cálculo independiente de los dos modelos sobre los CSV crudos,
  para los 20 advertisers.

## 4. Dificultades

- **Permisos de la cuenta compartida.** El usuario del grupo no puede crear roles IAM ni access keys, así que la EC2
  no tenía cómo acceder a S3; se resolvió con la access key de la cátedra (P13). La consola también mostraba errores
  de permisos: el de KMS se evitó desactivando las métricas detalladas de RDS, y el de Compute Optimizer no afecta
  a la instancia (P12).
- **Consola de RDS distinta a la de la clase.** El template *Free tier* ahora se llama *Sandbox* y por defecto
  viene marcado *Production*, el más caro (P11).
- **La API desplegada daba 503.** `/health` respondía pero ninguna consulta llegaba a la base: RDS solo aceptaba la EC2.
  Hubo que agregar al security group de RDS el security group de las tareas de ECS, no el del balanceador (P14).
- **Redirecciones a `http://` detrás del balanceador.** `/stats` sin barra final redirigía a una URL `http://` que no
  responde, porque uvicorn ignoraba el header `X-Forwarded-Proto` del balanceador. Se corrigió agregando
  `--proxy-headers --forwarded-allow-ips "*"` al comando del contenedor, en la imagen `v2` (P15).
- **Airflow importa todos los archivos de `dags/`.** El script para correr el pipeline sin Airflow estaba en esa
  carpeta y Airflow lo ejecutaba al escanearla; se movió afuera (P4).
- **SSL.** La API exige SSL por defecto, que RDS acepta pero el Postgres local no; se configura por variable (P10, D22).
- **Fechas en Airflow 3.** La corrida `@daily` del día X procesa el día X, no el anterior como en Airflow 2 (D9).
- **Conexiones abiertas.** En psycopg2, `with conexión:` cierra la transacción pero no la conexión; sin cerrarla,
  cada request dejaba una conexión abierta contra una base que acepta pocas (P8).

## 5. Limitaciones

- **TopCTR con un solo día de datos (P16).** Cada advertiser tiene ~1 click por día. El 31% de los clicks cae en
  productos sin impresiones ese día y se descarta, y en promedio menos de un producto del top 20 tiene CTR > 0; el resto
  del ranking lo define el desempate por impresiones. Con una ventana de 7 días no se pierde ningún click y cada
  advertiser tiene ~8 productos con CTR > 0. Queda como mejora: cambiar la ventana obliga a recalcular todo el historial.
- **Seguridad.** Los puertos 22 y 8080 de la EC2 están abiertos para la corrección (D23), la contraseña de la base va
  como variable de entorno del servicio y no en Secrets Manager (D24), y la access key de S3 queda guardada en la EC2
  (P13). Todo se cierra después de la corrección (ver `infra/README.md`).
- **Una sola tarea de ECS:** si se cae, la API no responde hasta que ECS la reemplaza.
