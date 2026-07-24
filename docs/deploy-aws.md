# AWS 배포 (Elastic Beanstalk + RDS)

FastAPI sports-search API를 **AWS Elastic Beanstalk**와 **Amazon RDS PostgreSQL**에 배포합니다.

> **참고:** 같은 계정의 예전 EB 앱 `SportSearchEngine`은 다른 프로젝트(Valkey/OpenAI 스택)입니다. 이 가이드는 이 저장소용 **`sports-search`** 리소스를 만듭니다.

## 아키텍처

```
모바일 클라이언트
    → Elastic Beanstalk (Python 3.12, gunicorn + uvicorn worker)
        → RDS PostgreSQL 16 (documents, entities, matches, search_logs)
        → (선택) Amazon Bedrock 하이브리드 질의 이해
```

- `/search`는 요청 시점에 외부 스포츠 API를 호출하지 않습니다.
- 실시간·최근 경기 데이터는 오프라인으로 적재합니다 (`ingest_api_football.py` 또는 JSONL).
- 배포 후 hook이 `bootstrap_deploy_demo.py`를 한 번 실행합니다 (멱등).

## 준비 사항

- AWS CLI 설정 (`aws sts get-caller-identity`)
- Python 3.12 + virtualenv
- `pip install awsebcli` (EB CLI)

## 1–3. 한 번에 프로비저닝 (RDS + EB)

저장소 루트에서 (AWS CLI 자격 증명 필요):

```bash
pip install awsebcli
./scripts/provision_aws.sh
```

`sports-search-db`(RDS)와 `sports-search-prod`(EB)를 만들고, DB 비밀번호를
`.deploy-rds-password`(gitignore)에 기록한 뒤 공개 CNAME을 출력합니다.

수동 단계는 아래와 같으며 결과는 동일합니다.

`ap-northeast-2`의 기본 VPC 서브넷을 사용합니다.

```bash
REGION=ap-northeast-2
VPC_ID=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true \
  --query 'Vpcs[0].VpcId' --output text --region "$REGION")

# DB subnet group (이미 있으면 skip)
aws rds create-db-subnet-group \
  --db-subnet-group-name sports-search-subnet \
  --db-subnet-group-description "sports-search RDS" \
  --subnet-ids $(aws ec2 describe-subnets --filters Name=vpc-id,Values=$VPC_ID \
    --query 'Subnets[*].SubnetId' --output text --region "$REGION") \
  --region "$REGION" || true

# Security group: VPC CIDR에서 Postgres 허용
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

사용 가능해질 때까지 대기:

```bash
aws rds wait db-instance-available --db-instance-identifier sports-search-db --region "$REGION"
RDS_HOST=$(aws rds describe-db-instances --db-instance-identifier sports-search-db \
  --query 'DBInstances[0].Endpoint.Address' --output text --region "$REGION")
echo "$RDS_HOST"
```

EB용 `DATABASE_URL` (async SQLAlchemy):

```bash
export DATABASE_URL="postgresql+asyncpg://sportsadmin:${RDS_PASSWORD}@${RDS_HOST}:5432/sports_search"
```

## 2. EB 애플리케이션 초기화

저장소 루트에서:

```bash
pip install awsebcli
eb init sports-search \
  --platform "Python 3.12 running on 64bit Amazon Linux 2023" \
  --region ap-northeast-2
```

저장소에 포함된 파일:

| 파일 | 용도 |
|------|------|
| `Procfile` | gunicorn + uvicorn worker (포트 8000) |
| `application.py` | ASGI 진입점 (`PYTHONPATH=src`) |
| `.ebextensions/01_healthcheck.config` | 인스턴스 health check `/health` |
| `.platform/hooks/postdeploy/01_bootstrap.sh` | 배포 시 데모 시드 |
| `.ebignore` | `.venv`, 큰 위키 dump 제외 |

## 3. 환경 생성

```bash
eb create sports-search-prod \
  --single \
  --instance-type t3.micro \
  --envvars "DATABASE_URL=${DATABASE_URL},APP_ENV=production,SEARCH_LOGGING_ENABLED=true"
```

`--single`로 **SingleInstance** 환경(로드 밸런서 없음)을 만듭니다.

선택적 Bedrock (인스턴스 역할에 `AmazonBedrockFullAccess` 또는 범위 제한된 invoke 정책 연결):

```bash
eb setenv BEDROCK_ENABLED=true BEDROCK_REGION=ap-northeast-2
```

업데이트 배포:

```bash
eb deploy
```

공개 URL:

```bash
eb status   # CNAME 필드
```

## 4. 스모크 테스트

```bash
./scripts/smoke_deploy.sh "http://$(eb status | awk '/CNAME/ {print $2}')"
```

샘플 데이터 기준 기대 질의:

| 질의 | 최상위 카드 |
|------|-------------|
| 손흥민 | `player_card` |
| 토트넘 지금 스코어 | `match_card` (live 데모) |
| 토트넘 최근 경기 | `match_card` (finished 데모) |
| 프리미어리그 | `article_card` |

## 5. 선택: 실제 경기 데이터

RDS에 접근 가능한 머신에서 (또는 `eb ssh`):

```bash
export DATABASE_URL=...
export API_FOOTBALL_KEY=...   # 절대 커밋하지 마세요
PYTHONPATH=src python scripts/ingest_api_football.py \
  --mode recent --team-id 47 --season 2024 --limit 2
```

무료 티어: 하루 약 100회 API 호출, 시즌은 2022–2024로 제한됩니다. `docs/api-football-ingest.md` 참고.

## 환경 변수

| 변수 | 필수 | 설명 |
|------|------|------|
| `DATABASE_URL` | 예 | `postgresql+asyncpg://...` |
| `APP_ENV` | 예 | `production`이면 SQL echo 비활성 |
| `BEDROCK_ENABLED` | 아니오 | 하이브리드 질의 이해 |
| `AI_SUMMARY_ENABLED` | 아니오 | Phase F 카드 요약 |
| `SEARCH_LOGGING_ENABLED` | 아니오 | 기본값 `true` |
| `API_FOOTBALL_KEY` | 아니오 | ingest 스크립트 전용 |

## 비용 / 제약 (포트폴리오 데모)

- **EB** SingleInstance `t3.micro` + **RDS** `db.t4g.micro`: 저비용. 데모하지 않을 때는 중지·삭제하세요.
- Single-AZ RDS이며 SingleInstance라 autoscaling·ALB가 없습니다.
- `/search`에 인증 / rate limiting이 없습니다.
- Bedrock을 켜면 요청당 LLM 비용이 발생합니다.
- 데모 데이터는 소규모입니다. 전체 위키 import는 로컬 전용입니다.

## Rollback

```bash
eb deploy --version <previous-label>
```

RDS 스키마는 additive입니다 (`search_logs`, entities). rollback 시 DB를 유지해도 안전합니다.

## 정리

```bash
eb terminate sports-search-prod
aws rds delete-db-instance --db-instance-identifier sports-search-db \
  --skip-final-snapshot --region ap-northeast-2
```
