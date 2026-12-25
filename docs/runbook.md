# AtlasRAG Runbook

Operational runbook for the AtlasRAG platform. Covers deployment, monitoring,
troubleshooting, and incident response.

## Architecture Overview

AtlasRAG is a permission-aware multimodal enterprise RAG platform deployed on
AWS using serverless components:

- **S3**: Document and artifact storage
- **SQS**: Ingestion queue with dead-letter queue
- **Step Functions**: Ingestion orchestration state machine
- **Lambda**: Ingestion and API compute
- **Cognito**: User authentication and authorization
- **Aurora Serverless v2**: PostgreSQL with pgvector (production)
- **CloudWatch**: Logs, metrics, dashboards, alarms
- **Budgets**: Cost controls
- **WAF**: API edge protection

## Deployment

### Prerequisites

- Terraform >= 1.0
- AWS CLI configured (for prod)
- Docker and docker compose (for local development with LocalStack)
- Python 3.12 with uv

### Local Development (LocalStack)

```bash
# Start infrastructure
make up

# Run migrations
make migrate-up

# Generate seed corpus
make seed

# Initialize Terraform for LocalStack
cd infra/envs/dev
terraform init
terraform plan -var-file=terraform.tfvars

# Apply (requires LocalStack running)
terraform apply -var-file=terraform.tfvars
```

### Production Deployment

```bash
# Configure AWS credentials
export AWS_PROFILE=atlasrag-prod
export AWS_REGION=us-east-1

# Initialize Terraform
cd infra/envs/prod
terraform init

# Review plan
terraform plan -var-file=terraform.tfvars

# Apply (user confirmation required)
terraform apply -var-file=terraform.tfvars
```

### Destroy

```bash
# Local dev
cd infra/envs/dev
terraform destroy -var-file=terraform.tfvars

# Production (requires explicit confirmation)
cd infra/envs/prod
terraform destroy -var-file=terraform.tfvars
```

## Monitoring

### CloudWatch Dashboard

The `atlasrag-{env}` dashboard displays:

- Lambda invocations, errors, and duration
- SQS queue depth and message age
- API Gateway latency and error rates

### Alarms

CloudWatch alarms are configured for:

- Lambda error rate > 5%
- Lambda duration > 25s (near 30s timeout)
- SQS approximate age of oldest message > 300s

### Budget Alerts

- 80% of monthly budget: warning notification
- 100% of monthly budget: critical notification

## Troubleshooting

### Lambda Function Errors

1. Check CloudWatch logs:
   ```bash
   aws logs describe-log-groups --log-group-name-prefix "/aws/lambda/atlasrag"
   aws logs tail /aws/lambda/atlasrag-dev --follow
   ```

2. Common causes:
   - Missing environment variables (DATABASE_URL, AWS_REGION)
   - IAM role missing S3/SQS permissions
   - Cold start timeout (increase Lambda timeout or memory)

### SQS Message Processing

1. Check queue depth:
   ```bash
   aws sqs get-queue-attributes \
       --queue-url https://sqs.us-east-1.amazonaws.com/123456789012/atlasrag-ingest-dev \
       --attribute-names ApproximateNumberOfMessages
   ```

2. Check DLQ for failed messages:
   ```bash
   aws sqs receive-message \
       --queue-url https://sqs.us-east-1.amazonaws.com/123456789012/atlasrag-ingest-dlq-dev
   ```

### Cognito Authentication Issues

1. Verify user pool:
   ```bash
   aws cognito-idp describe-user-pool --user-pool-id <USER_POOL_ID>
   ```

2. Check OIDC discovery endpoint:
   ```bash
   curl https://cognito-idp.us-east-1.amazonaws.com/<USER_POOL_ID>/.well-known/openid-configuration
   ```

### Database Connection Issues

1. Verify PostgreSQL health:
   ```bash
   pg_isready -h localhost -p 5432 -U atlasrag
   ```

2. Check migration status:
   ```bash
   make migrate-up
   ```

## Incident Response

### High Error Rate

1. Check CloudWatch dashboard for error spikes
2. Review Lambda logs for stack traces
3. Check downstream dependencies (PostgreSQL, S3, SQS)
4. Rollback if recent deployment

### High Latency

1. Check Lambda duration metrics
2. Check database query performance
3. Consider increasing Lambda memory or provisioned concurrency
4. Check for cold starts

### Cost Spike

1. Check CloudWatch Budgets dashboard
2. Review S3 storage growth
3. Check Lambda invocation count
4. Scale down non-essential resources

## Maintenance

### Regular Tasks

- Review CloudWatch alarms monthly
- Rotate Cognito user pool secrets annually
- Review IAM policies quarterly
- Archive old SQS DLQ messages
- Vacuum and analyze PostgreSQL tables

### Upgrades

- Terraform provider: review changelog before upgrading
- Python dependencies: `uv lock --upgrade-package <package>`
- Docker images: update `docker-compose.yml` image tags

## Contact

- On-call: ops-team@example.com
- Escalation: eng-lead@example.com
