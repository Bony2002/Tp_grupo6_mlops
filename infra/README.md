# AWS setup checklist

Fill in as you go — this becomes the "pasos y dificultades" part of the report.
Turn things off when not in use (RDS stop, EC2 stop, ECS service desired count 0).

## S3
- [ ] Create bucket `<bucket>`
- [ ] `python data/generate_data.py && aws s3 cp data/local/raw/ s3://<bucket>/raw/ --recursive`

## RDS (Postgres)
Done the way the class slides show ("4. Mundo Cloud"). Region **us-east-2**.
Create the EC2 instance first: RDS links to it while being created.
- [ ] RDS → Create database → **Create with full configuration** (not the express option)
- [ ] PostgreSQL, template **Sandbox** (the console's new name for Free tier, P11), Single-AZ, `db.t4g.micro`
- [ ] Monitoring: untick *Collect detailed database and per-query metrics* (needs KMS permissions we don't have, P12)
- [ ] Identifier `grupo-<N>-2026-rds`, master user `postgres`, self-managed password
- [ ] Connectivity: **Connect to an EC2 compute resource** → pick the Airflow instance.
      This sets Public access = No and creates the SGs that let EC2 reach port 5432
- [ ] Additional configuration: initial database name `adtech`, backups off
- [ ] Once the ECS service exists: in the RDS security group, allow 5432 from the ECS service's SG
- [ ] From the EC2 instance (RDS is not public, so not from a laptop):
      `PG_HOST=<endpoint> PG_USER=postgres PG_PASSWORD=... PG_DB=adtech python db/init_db.py`
      → creates the `adtech` and `airflow` databases and the recommendations table

## EC2 + Airflow
- [ ] Launch t2.small (or t3.small) Ubuntu; attach an IAM role with S3 read/write on `<bucket>`
- [ ] Add swap (2 GB RAM is tight for Airflow 3):
      `sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile`
- [ ] Install Airflow with the constraints file + `pip install -r pipeline/requirements.txt`
- [ ] `airflow.cfg` → `[database] sql_alchemy_conn = postgresql+psycopg2://<user>:<pass>@<rds-host>/airflow`
- [ ] Point `dags_folder` at `<repo>/pipeline/dags` (or symlink)
- [ ] Export `PG_*` and `DATA_ROOT=s3://<bucket>` in the shell that starts Airflow
- [ ] `airflow db migrate`, then start api-server / scheduler / dag-processor with `-D`
- [ ] Security group: SSH (22) and Airflow (8080) from **Anywhere**, so the professor can check it (D23).
      Use a strong Airflow password

## ECS Express Mode (API)
- [ ] Create ECR repo, `docker build -t <ecr-uri> api/ && docker push <ecr-uri>`
      (on an Apple Silicon Mac: `docker build --platform linux/amd64 ...`)
- [ ] Create Express Mode service from the image: container port **8000**, health check path `/health`
      (step by step, with roles and network: `api/DEPLOY_AWS.md`)
- [ ] Env vars: `PG_HOST=<rds-endpoint>, PG_PORT=5432, PG_DB=adtech, PG_USER, PG_PASSWORD,
      PG_SSLMODE=require, API_DATE_POLICY=latest, APP_TIMEZONE=America/Buenos_Aires`
- [ ] Check the public URL: `/health` (API up), `/ready` (API reaches RDS), `/docs`,
      `/recommendations/<adv>/top_ctr`, `/history/<adv>/`, `/stats/`
