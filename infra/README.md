# Infraestructura en AWS

Cómo quedó armado todo en la cuenta de la cátedra (región **us-east-2**), qué hacer el día de la corrección
y qué apagar después. Las decisiones y problemas citados (D#, P#) están en `DECISIONES_Y_PROBLEMAS.md`.

```
S3 grupo-6-2026-adtech ──► EC2 (Airflow) ──► RDS PostgreSQL (privada) ◄── ECS Express (API) ◄── internet (HTTPS)
     raw/ filtered/ models/        DAG diario        adtech + airflow
```

## Cómo se armó

### S3
- Bucket `grupo-6-2026-adtech`. Los CSV generados por `data/generate_data.py` se subieron a `raw/`:
  `aws s3 cp data/local/raw/ s3://grupo-6-2026-adtech/raw/ --recursive`.
- El pipeline escribe los resultados intermedios en `filtered/{ds}/` y `models/{ds}/` del mismo bucket.

### EC2 (Airflow)
- Instancia Ubuntu creada **antes** que la RDS, porque la RDS se conecta a ella al crearse (D17).
- Security group: SSH (22) y Airflow (8080) abiertos a cualquier IP para que el profesor pueda entrar (D23).
- Credenciales de S3: el usuario del grupo no puede crear roles IAM ni access keys (P13). Se cargó con
  `aws configure` la access key que nos pasó la cátedra (aws cli instalada con `snap`).
- Airflow 3 con su archivo de constraints + `pip install -r pipeline/requirements.txt`.
  En `airflow.cfg`: `[database] sql_alchemy_conn = postgresql+psycopg2://<usuario>:<contraseña>@<endpoint RDS>/airflow`,
  y `dags_folder` apuntando a `pipeline/dags` del repo. Después `airflow db migrate`.
- Airflow lee las variables del pipeline del entorno, así que se exportan en la misma terminal antes de levantarlo:
  `PG_HOST`, `PG_PORT`, `PG_DB=adtech`, `PG_USER`, `PG_PASSWORD`, `DATA_ROOT=s3://grupo-6-2026-adtech`.

### RDS (PostgreSQL)
- *Create with full configuration*, template **Sandbox** (el antiguo *Free tier*, P11), Single-AZ, `db.t4g.micro`,
  backups apagados, sin métricas detalladas (piden permisos de KMS que no tenemos, P12).
- **Connect to an EC2 compute resource** → la instancia de Airflow: deja la base privada y crea los security groups
  para que la EC2 llegue al puerto 5432 (D17).
- Desde la EC2, `python db/init_db.py` crea las bases `adtech` (recomendaciones) y `airflow` (metadatos de Airflow)
  y la tabla de `db/schema.sql` (D18).
- Para la API se agregó al security group de RDS (`rds-ec2-17`) una regla 5432 con origen el security group de las
  tareas de ECS (P14).

### ECS Express Mode (API)
Ver `api/DEPLOY_AWS.md`: imagen en ECR, servicio `grupo-6-2026-api`, puerto 8000, health check `/health`,
0.25 vCPU / 0.5 GB, 1 tarea (D24).

## Día de la corrección (jueves 17/12)

1. **Encender RDS** y esperar a que esté *Available*. (Una RDS detenida se vuelve a encender sola a los 7 días.)
2. **Encender la EC2.** Su DNS público cambia cada vez que arranca: anotarlo para pasárselo al corrector.
3. Entrar por SSH, **cargar las variables** de la sección EC2 (están guardadas en `~/tp.env`) y levantar Airflow
   en la misma terminal:
   ```bash
   cd ~/Tp_grupo6_mlops && source .venv/bin/activate
   set -a; source ~/tp.env; set +a
   airflow api-server -D; airflow scheduler -D; airflow dag-processor -D
   ```
   Si se levantan sin las variables, las tareas fallan con `KeyError: 'PG_HOST'`.
4. En Airflow, revisar que el DAG `adtech_recommendations` esté **despausado**. Con `catchup=True` corre solo los
   días que faltan, de a uno (`max_active_runs=1`); esperar a que el del día esté en *success*.
5. Revisar que el servicio de ECS tenga **1 tarea corriendo** y probar:
   ```bash
   URL=https://gr-21a60ed503cd45d0bc8de86d2e4403ed.ecs.us-east-2.on.aws
   curl $URL/ready                                            # 200; si da 503, ver P14 o RDS apagada
   curl $URL/stats/
   curl $URL/recommendations/2WPF1NXECF3G6NUMWDO7/top_ctr      # la fecha del JSON tiene que ser la de hoy
   curl -sI $URL/stats | grep -i location                      # https:// (P15, requiere la imagen v2)
   ```
6. Pasarle al corrector la URL de la API y la de Airflow (`http://<DNS público de la EC2>:8080`) con su usuario.

## Después de la corrección

- [ ] Avisarle a la cátedra que se puede desactivar la access key, y borrar `~/.aws/credentials` de la EC2 (P13).
- [ ] Cerrar los puertos 22 y 8080 del security group de la EC2 (D23).
- [ ] Bajar el servicio de ECS a 0 tareas o borrarlo.
- [ ] Detener la EC2 y la RDS (o borrarlas, si la cátedra no las necesita más).
- [ ] Revisar en *Billing* que no quede nada generando gastos.
