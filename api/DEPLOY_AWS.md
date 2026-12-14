# Publicar la API en AWS ECS Express Mode

Guía para el responsable del despliegue. No se ejecutaron estos pasos ni se crearon recursos en la cuenta del grupo. Requiere la base RDS y su esquema ya preparados. Usar la misma región/VPC que acordaron; el ZIP menciona `us-east-2`.

## 1. Preparar la imagen

Desde la carpeta de la API:

```bash
docker build --platform linux/amd64 -t adtech-api:tp2 .
```

Usar una arquitectura compatible al crear el servicio, por ejemplo X86_64 para esta imagen. Crear o usar un repositorio privado ECR llamado `adtech-api`; seguir los comandos “View push commands” de ese repositorio para autenticar Docker, etiquetar y subir `adtech-api:tp2`. Usar un tag nuevo al actualizar el código.

## 2. Roles y red

Express Mode requiere un execution role y un infrastructure role. El primero usa `AmazonECSTaskExecutionRolePolicy` y confianza en `ecs-tasks.amazonaws.com`; el segundo, `AmazonECSInfrastructureRoleforExpressGatewayServices` y confianza en `ecs.amazonaws.com`. Quien crea el servicio necesita poder pasar esos roles. Para esta API, la conexión PostgreSQL con usuario y contraseña no requiere un task role adicional.

Seleccionar la VPC de RDS. Para disponer de una URL pública con Express Mode, elegir subnets públicas en al menos dos zonas de disponibilidad; las subnets privadas producen un balanceador interno. RDS puede conservarse privado. Permitir TCP 5432 en el SG de RDS desde el SG de las tareas ECS y desde el SG de EC2/Airflow. Comprobar también las rutas y reglas que permitan al servicio obtener la imagen, secretos y enviar logs.

## 3. Configuración del contenedor

- Imagen: URI completa de ECR con el tag recién subido.
- Puerto del contenedor: `8000`.
- Health check path: `/health` (establecerlo explícitamente).
- Variables normales: `PG_HOST`, `PG_PORT=5432`, `PG_DB=adtech`, `PG_USER`, `PG_SSLMODE=require`, `APP_TIMEZONE=America/Buenos_Aires` y `API_DATE_POLICY=today` o `latest` según lo acordado.
- Contraseña: inyectar `PG_PASSWORD` desde Secrets Manager, sin incorporarla al Dockerfile.

Ejemplo de `primary-container.json` para completar con valores de la cuenta (los campos entre `<...>` son placeholders):

```json
{
  "image": "<ACCOUNT>.dkr.ecr.<REGION>.amazonaws.com/adtech-api:tp2",
  "containerPort": 8000,
  "environment": [
    {"name": "PG_HOST", "value": "<RDS_ENDPOINT>"},
    {"name": "PG_PORT", "value": "5432"},
    {"name": "PG_DB", "value": "adtech"},
    {"name": "PG_USER", "value": "<API_READER_USER>"},
    {"name": "PG_SSLMODE", "value": "require"},
    {"name": "APP_TIMEZONE", "value": "America/Buenos_Aires"},
    {"name": "API_DATE_POLICY", "value": "today"}
  ],
  "secrets": [
    {"name": "PG_PASSWORD", "valueFrom": "<SECRET_ARN>:password::"}
  ]
}
```

El sufijo `:password::` corresponde a un secreto JSON con clave `password`. Si el secreto contiene sólo la contraseña como texto, usar el ARN sin ese sufijo. Los secretos pertenecen al campo `secrets`, no a `environment`.

Agregar al execution role `secretsmanager:GetSecretValue` para ese secreto y, si corresponde una clave KMS propia, `kms:Decrypt`. Después de rotar un secreto, desplegar tareas nuevas para que reciban el valor actualizado.

`PG_SSLMODE=require` cifra el tráfico. Para verificar también identidad y certificado del servidor, usar `verify-full` y proporcionar la CA oficial de RDS mediante `PG_SSLROOTCERT`. El Dockerfile actual no copia certificados extra: si se elige esa configuración, agregar el archivo CA público a la imagen y configurar su ruta, o montarlo mediante la solución de despliegue elegida.

## 4. Crear el servicio

Se puede completar la configuración en la consola de ECS Express Mode. Para CLI, usar una versión que incluya `create-express-gateway-service`. Preparar `network.json`:

```json
{
  "subnets": ["<PUBLIC_SUBNET_A>", "<PUBLIC_SUBNET_B>"],
  "securityGroups": ["<ECS_TASKS_SECURITY_GROUP>"]
}
```

```bash
aws ecs create-express-gateway-service \
  --service-name adtech-api \
  --primary-container file://primary-container.json \
  --execution-role-arn '<EXECUTION_ROLE_ARN>' \
  --infrastructure-role-arn '<INFRASTRUCTURE_ROLE_ARN>' \
  --health-check-path /health \
  --network-configuration file://network.json \
  --scaling-target '{"minTaskCount":1,"maxTaskCount":1}' \
  --monitor-resources
```

Los nombres de claves correctos de red son `subnets` y `securityGroups`. Reemplazar los placeholders y seleccionar región antes de ejecutar. Una tarea es una configuración sencilla para la demo; no aporta redundancia.

## 5. Verificar la publicación

Esperar estado `ACTIVE`, revisar logs de CloudWatch y usar la URL HTTPS que devuelve Express Mode. Probar `/health`, `/ready`, ambos modelos, `/stats/` y `/history/` con un advertiser cargado. `/health` no comprueba RDS: un servicio saludable puede devolver 503 en `/ready` si faltan permisos, red o esquema.

Una respuesta 404 de recomendaciones indica que no hay filas para la combinación solicitada; revisar fecha/política y ejecución del pipeline. Una respuesta 503 requiere revisar configuración, permisos y conectividad. ECS no crea la tabla ni ejecuta el pipeline. Coordinar con el grupo el periodo en que los recursos deben permanecer disponibles para la corrección.

## Fuentes oficiales consultadas el 11/12/2026

- [Primer servicio Express Mode](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-getting-started.html)
- [Contenedor: puerto, environment y secrets](https://docs.aws.amazon.com/AmazonECS/latest/APIReference/API_ExpressGatewayContainer.html)
- [Recursos y red de Express Mode](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-work.html)
- [Configuración de red](https://docs.aws.amazon.com/AmazonECS/latest/APIReference/API_ExpressGatewayServiceNetworkConfiguration.html)
- [Secrets Manager en ECS](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/secrets-envvar-secrets-manager.html)
- [Permisos del execution role](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_execution_IAM_role.html)
- [Subir una imagen a ECR](https://docs.aws.amazon.com/AmazonECR/latest/userguide/docker-push-ecr-image.html)
- [TLS en RDS PostgreSQL](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/PostgreSQL.Concepts.General.SSL.html)
