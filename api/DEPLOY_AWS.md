# Despliegue de la API en ECS Express Mode

Lo que hicimos (D24, P14) y cómo subir una versión nueva. Región **us-east-2**.

## Cómo está desplegada

| Qué | Valor |
|---|---|
| Imagen | ECR `grupo-6-2026-api`, construida en la EC2 (x86, igual que ECS; en una Mac con Apple Silicon habría que usar `--platform linux/amd64`) |
| Servicio | `grupo-6-2026-api`, ECS Express Mode |
| Contenedor | puerto **8000**, health check **`/health`** |
| Tamaño | 0.25 vCPU / 0.5 GB, mínimo y máximo **1 tarea** (los valores por defecto, 1 vCPU / 2 GB y hasta 20 tareas, cuestan varias veces más) |
| Roles | `ecsTaskExecutionRole` y `ecsInfrastructureRoleForExpressServices`, ya existían en la cuenta |
| Variables | `PG_HOST=<endpoint RDS>`, `PG_PORT=5432`, `PG_DB=adtech`, `PG_USER`, `PG_PASSWORD`, `PG_SSLMODE=require`, `API_DATE_POLICY=latest`, `APP_TIMEZONE=America/Buenos_Aires` |

`PG_PASSWORD` va como variable de entorno del servicio, como en la clase. Lo más seguro sería Secrets Manager
(campo `secrets` del contenedor), pero el usuario del grupo tiene permisos limitados y para el TP no hacía falta.

### Red: la API tiene que poder llegar a RDS (P14)

RDS es privada y solo aceptaba conexiones de la EC2. En el security group de RDS (`rds-ec2-17`) hay una regla
PostgreSQL 5432 cuyo origen es el **security group de las tareas** de ECS (`default-grupo-6-2026-api-…`),
no el del balanceador. Si `/health` da 200 pero `/ready` da 503, revisar primero esa regla y que la RDS esté encendida.

## Subir una versión nueva

Desde la EC2, en la carpeta `api/` del repo actualizado (`git pull`):

```bash
ACCOUNT=<id de la cuenta>
REPO=$ACCOUNT.dkr.ecr.us-east-2.amazonaws.com/grupo-6-2026-api
aws ecr get-login-password --region us-east-2 | docker login --username AWS --password-stdin $ACCOUNT.dkr.ecr.us-east-2.amazonaws.com
docker build -t $REPO:v2 .
docker push $REPO:v2
```

Después, en la consola de ECS → servicio `grupo-6-2026-api` → **Update**, cambiar la imagen a `:v2` y guardar.
Usar siempre un tag nuevo (`v2`, `v3`…): con el mismo tag no queda claro qué versión corre.

Al terminar el deploy, probar:

```bash
URL=https://gr-21a60ed503cd45d0bc8de86d2e4403ed.ecs.us-east-2.on.aws
curl $URL/health      # 200: la API está viva
curl $URL/ready       # 200: llega a RDS
curl -sI $URL/stats | grep -i location   # tiene que decir https:// (P15)
curl $URL/recommendations/2WPF1NXECF3G6NUMWDO7/top_ctr
```
