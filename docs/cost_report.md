# AtlasRAG Cost Report

Cost breakdown and optimization guidance for AtlasRAG AWS deployment.

## Estimated Monthly Costs (Development)

| Service | Configuration | Est. Cost/Month |
|---------|---------------|-----------------|
| Lambda | 512 MB, 1M invocations | $5–10 |
| API Gateway | 1M requests | $3.50 |
| S3 Standard | 10 GB storage | $0.23 |
| SQS | 1M requests | $0.40 |
| Step Functions | 10K transitions | $2.50 |
| Cognito | 500 MAU | $11.00 |
| CloudWatch | Logs + dashboards | $5–10 |
| Budgets | Free tier | $0 |
| WAF | 1M requests | $5.00 |
| **Total** | | **~$32–42** |

## Estimated Monthly Costs (Production)

| Service | Configuration | Est. Cost/Month |
|---------|---------------|-----------------|
| Aurora Serverless v2 | 2 ACU, 730 hrs | $400–600 |
| Lambda | 1 GB, 10M invocations | $30–50 |
| API Gateway | 10M requests | $35.00 |
| S3 Standard | 500 GB storage | $11.50 |
| S3 requests | 10M requests | $5.00 |
| SQS | 10M requests | $4.00 |
| Step Functions | 100K transitions | $25.00 |
| Cognito | 50K MAU | $275.00 |
| CloudWatch | Logs + metrics + dashboards | $100–200 |
| Budgets | Free tier | $0 |
| WAF | 10M requests | $50.00 |
| Data transfer | 1 TB out | $90.00 |
| **Total** | | **~$1,026–1,290** |

## Cost Optimization Recommendations

1. **Right-size Lambda**: Start with 512 MB, adjust based on memory metrics
2. **S3 lifecycle policies**: Transition to Glacier after 30 days for infrequently accessed documents
3. **SQS batching**: Use `SendMessageBatch` to reduce API call costs
4. **CloudWatch log retention**: Set to 7 days for dev, 30 days for prod
5. **Aurora Serverless**: Use auto-pause for dev environments
6. **Cognito**: Use the free tier (50,000 MAU) where possible

## Budget Alerts

Configured via CloudWatch Budgets:

- **Dev**: $50/month (80% warning, 100% critical)
- **Prod**: $500/month (80% warning, 100% critical)

## Cost Review

Reviewed monthly. Unexpected spend > 20% over budget triggers investigation.
