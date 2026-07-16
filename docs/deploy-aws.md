# AWS deployment (Elastic Beanstalk + RDS)

Deploy the FastAPI sports-search API to **AWS Elastic Beanstalk** with **Amazon RDS PostgreSQL**.

> **Note:** An older EB app `SportSearchEngine` in the same account is a different project (Valkey/OpenAI stack). This guide creates **`sports-search`** resources for this repo.

## Architecture

```
Mobile client
    → Elastic Beanstalk (Python 3.12, gunicorn + uvicorn workers)
        → RDS PostgreSQL 16 (documents, entities, matches, search_logs)
        → (optional) Amazon Bedrock for hybrid query understanding
```

- `/search` never calls external sports APIs at request time.
- Live/recent match data is ingested offline (`ingest_api_football.py` or JSONL).
- Post-deploy hook runs `bootstrap_deploy_demo.py` once (idempotent).

## Prerequisites

- AWS CLI configured (`aws sts get-caller-identity`)
- Python 3.12 + virtualenv
- `pip install awsebcli` (EB CLI)

## 1–3. One-shot provision (RDS + EB)

From repo root (requires AWS CLI credentials):

```bash
pip install awsebcli
./scripts/provision_aws.sh
```

This creates `sports-search-db` (RDS) and `sports-search-prod` (EB), writes the DB password to `.deploy-rds-password` (gitignored), and prints the public CNAME.

Manual step-by-step (same outcome) follows below.

Use the default VPC subnets in `ap-northeast-2`.

```bash
REGION=ap-northeast-2
VPC_ID=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true \
  --query 'Vpcs[0].VpcId' --output text --region "$REGION")

# DB subnet group (skip if already exists)
aws rds create-db-subnet-group \
  --db-subnet-group-name sports-search-subnet \
  --db-subnet-group-description "sports-search RDS" \
  --subnet-ids $(aws ec2 describe-subnets --filters Name=vpc-id,Values=$VPC_ID \
    --query 'Subnets[*].SubnetId' --output text --region "$REGION") \
  --region "$REGION" || true

# Security group: Postgres from VPC CIDR
RDS_SG=$(aws ec2 create-security-group \
  --group-name sports-search-rds-sg \
  --description "sports-search RDS" \
  --vpc-id "$VPC_ID" \
  --region "$REGION" \
  --query GroupId --output text 2>/dev/null || \
  aws ec2 describe-security-groups --filters Name=group-name,Values=sports-search-rds-sg \
  --query 'SecurityGroups[0].GroupId' --output text --region "$REGION")

VPC_CIDR=$(aws ec2 describe-vpcs --vpc-ids "$VPC_ID" \
  --query 'Vpcs[0].CidrBlock' --output text --region "$REGION")
aws ec2 authorize-security-group-ingress \
  --group-id "$RDS_SG" --protocol tcp --port 5432 --cidr "$VPC_CIDR" \
  --region "$REGION" 2>/dev/null || true

RDS_PASSWORD='CHANGE_ME_STRONG_PASSWORD'

aws rds create-db-instance \
  --db-instance-identifier sports-search-db \
  --db-instance-class db.t4g.micro \
  --engine postgres \
  --engine-version 16 \
  --master-username sportsadmin \
  --master-user-password "$RDS_PASSWORD" \
  --allocated-storage 20 \
  --db-name sports_search \
  --db-subnet-group-name sports-search-subnet \
  --vpc-security-group-ids "$RDS_SG" \
  --backup-retention-period 1 \
  --no-publicly-accessible \
  --region "$REGION"
```

Wait until available:

```bash
aws rds wait db-instance-available --db-instance-identifier sports-search-db --region "$REGION"
RDS_HOST=$(aws rds describe-db-instances --db-instance-identifier sports-search-db \
  --query 'DBInstances[0].Endpoint.Address' --output text --region "$REGION")
echo "$RDS_HOST"
```

`DATABASE_URL` for EB (async SQLAlchemy):

```bash
export DATABASE_URL="postgresql+asyncpg://sportsadmin:${RDS_PASSWORD}@${RDS_HOST}:5432/sports_search"
```

## 2. Initialize EB application

From repo root:

```bash
pip install awsebcli
eb init sports-search \
  --platform "Python 3.12 running on 64bit Amazon Linux 2023" \
  --region ap-northeast-2
```

Repo ships:

| File | Purpose |
|------|---------|
| `Procfile` | gunicorn + uvicorn workers on port 8000 |
| `application.py` | ASGI entry (`PYTHONPATH=src`) |
| `.ebextensions/01_healthcheck.config` | ALB health check `/health` |
| `.platform/hooks/postdeploy/01_bootstrap.sh` | demo seed on deploy |
| `.ebignore` | exclude `.venv`, large wiki dumps |

## 3. Create environment

```bash
eb create sports-search-prod \
  --instance-type t3.micro \
  --envvars "DATABASE_URL=${DATABASE_URL},APP_ENV=production,SEARCH_LOGGING_ENABLED=true"
```

Optional Bedrock (attach IAM policy `AmazonBedrockFullAccess` or scoped invoke to instance role):

```bash
eb setenv BEDROCK_ENABLED=true BEDROCK_REGION=ap-northeast-2
```

Deploy updates:

```bash
eb deploy
```

Public URL:

```bash
eb status   # CNAME field
```

## 4. Smoke test

```bash
./scripts/smoke_deploy.sh "http://$(eb status | awk '/CNAME/ {print $2}')"
```

Expected demo queries (sample data):

| Query | Top card |
|-------|----------|
| 손흥민 | `player_card` |
| 토트넘 지금 스코어 | `match_card` (live demo) |
| 토트넘 최근 경기 | `match_card` (finished demo) |
| 프리미어리그 | `article_card` |

## 5. Optional: real match data

From a machine that can reach RDS (or `eb ssh` into the instance):

```bash
export DATABASE_URL=...
export API_FOOTBALL_KEY=...   # never commit
PYTHONPATH=src python scripts/ingest_api_football.py \
  --mode recent --team-id 47 --season 2024 --limit 2
```

Free tier: ~100 API calls/day; seasons limited to 2022–2024. See `docs/api-football-ingest.md`.

## Environment variables

| Variable | Required | Notes |
|----------|----------|-------|
| `DATABASE_URL` | yes | `postgresql+asyncpg://...` |
| `APP_ENV` | yes | `production` disables SQL echo |
| `BEDROCK_ENABLED` | no | hybrid query understanding |
| `AI_SUMMARY_ENABLED` | no | Phase F card summaries |
| `SEARCH_LOGGING_ENABLED` | no | default `true` |
| `API_FOOTBALL_KEY` | no | ingest scripts only |

## Cost / constraints (portfolio demo)

- **EB** `t3.micro` + **RDS** `db.t4g.micro`: low cost; stop/delete when not demoing.
- Single-AZ RDS; no autoscaling in prototype.
- No auth / rate limiting on `/search`.
- Bedrock adds per-request LLM cost when enabled.
- Demo data is small (4 wiki docs + 2 matches); full wiki import is local-only.

## Rollback

```bash
eb deploy --version <previous-label>
```

RDS schema is additive (`search_logs`, entities). Safe to keep DB on rollback.

## Teardown

```bash
eb terminate sports-search-prod
aws rds delete-db-instance --db-instance-identifier sports-search-db \
  --skip-final-snapshot --region ap-northeast-2
```
