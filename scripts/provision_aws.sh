#!/usr/bin/env bash
# Provision RDS + create EB env for sports-search (ap-northeast-2).
# Usage: ./scripts/provision_aws.sh
# Requires: aws CLI, openssl, awsebcli (pip install awsebcli)

set -euo pipefail

REGION="${AWS_REGION:-ap-northeast-2}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PASSWORD_FILE="$ROOT/.deploy-rds-password"
if [[ -f "$PASSWORD_FILE" ]]; then
  RDS_PASSWORD="$(cat "$PASSWORD_FILE")"
else
  RDS_PASSWORD="$(openssl rand -base64 24 | tr -d '/+=' | head -c 24)"
  echo "$RDS_PASSWORD" > "$PASSWORD_FILE"
  chmod 600 "$PASSWORD_FILE"
  echo "Wrote RDS password to $PASSWORD_FILE (gitignored)"
fi

VPC_ID=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true \
  --query 'Vpcs[0].VpcId' --output text --region "$REGION")
SUBNETS=$(aws ec2 describe-subnets --filters Name=vpc-id,Values="$VPC_ID" \
  --query 'Subnets[*].SubnetId' --output text --region "$REGION")

aws rds create-db-subnet-group \
  --db-subnet-group-name sports-search-subnet \
  --db-subnet-group-description "sports-search RDS" \
  --subnet-ids $SUBNETS \
  --region "$REGION" 2>/dev/null || echo "subnet group exists"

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

if ! aws rds describe-db-instances --db-instance-identifier sports-search-db \
  --region "$REGION" &>/dev/null; then
  echo "Creating RDS sports-search-db..."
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
else
  echo "RDS sports-search-db already exists"
fi

echo "Waiting for RDS (often 5–10 min)..."
aws rds wait db-instance-available --db-instance-identifier sports-search-db --region "$REGION"
RDS_HOST=$(aws rds describe-db-instances --db-instance-identifier sports-search-db \
  --query 'DBInstances[0].Endpoint.Address' --output text --region "$REGION")

DATABASE_URL="postgresql+asyncpg://sportsadmin:${RDS_PASSWORD}@${RDS_HOST}:5432/sports_search"
echo "DATABASE_URL ready (password in $PASSWORD_FILE)"

if [[ ! -d .elasticbeanstalk ]]; then
  eb init sports-search \
    --platform "Python 3.12 running on 64bit Amazon Linux 2023" \
    --region "$REGION"
fi

if ! eb status sports-search-prod &>/dev/null; then
  echo "Creating EB environment sports-search-prod..."
  eb create sports-search-prod \
    --single \
    --instance-type t3.micro \
    --envvars "DATABASE_URL=${DATABASE_URL},APP_ENV=production,SEARCH_LOGGING_ENABLED=true"
else
  echo "EB env exists; deploying..."
  eb setenv "DATABASE_URL=${DATABASE_URL}" APP_ENV=production SEARCH_LOGGING_ENABLED=true
  eb deploy
fi

CNAME=$(eb status sports-search-prod | awk '/CNAME/ {print $2}')
echo ""
echo "Public URL: http://${CNAME}"
echo "Smoke: ./scripts/smoke_deploy.sh http://${CNAME}"
