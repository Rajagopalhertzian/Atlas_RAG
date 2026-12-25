# AtlasRAG SLOs (Service Level Objectives)

Service level objectives and indicators for the AtlasRAG platform.

## Availability

| Service | Target | Measurement |
|---------|--------|-------------|
| API availability | 99.9% | Successful HTTP responses / total requests |
| Ingestion pipeline | 99.5% | Successfully indexed docs / total submitted docs |
| Authentication | 99.9% | Successful token issues / total token requests |

## Latency (p95)

| Operation | Target | Condition |
|-----------|--------|-----------|
| Health check | < 100 ms | Idle system |
| Document query (chat) | < 2 s | Warm cache, < 10 chunks retrieved |
| Document upload | < 5 s | < 10 MB file |
| Ingestion start (SQS) | < 1 s | Message enqueued |
| Lambda cold start | < 3 s | First invocation after idle |

## Error Rates

| Metric | Target | Condition |
|--------|--------|-----------|
| API 5xx errors | < 0.1% | All endpoints |
| Ingestion failures | < 1% | All submitted documents |
| Auth failures (legitimate users) | < 0.5% | Valid credentials |

## Throughput

| Metric | Target | Condition |
|--------|--------|-----------|
| Concurrent chat users | 100 | Sustained |
| Documents ingested/hour | 500 | Batch mode |
| API requests/second | 50 | Burst |

## SLIs (Service Level Indicators)

### API Availability SLI

```
availability = (successful_requests / total_requests) * 100
```

Successful = HTTP 2xx response. Measured over 5-minute windows.

### Ingestion Success SLI

```
ingestion_success = (indexed_documents / submitted_documents) * 100
```

A document is "indexed" when its status reaches `INDEXED` in the document store.

### Latency SLI

p95 latency measured over 1-minute windows, excluding outliers (requests > 30s).

## Error Budgets

| Service | Monthly Error Budget | Burn Rate Alert |
|---------|---------------------|-----------------|
| API | 0.1% of requests | 10% of budget burned in 1 hour |
| Ingestion | 1% of documents | 20% of budget burned in 1 hour |
| Auth | 0.5% of requests | 15% of budget burned in 1 hour |

When error budget is exhausted:
- No new feature deployments
- Focus on reliability improvements
- On-call escalation triggered

## Monitoring

All SLIs are measured via CloudWatch metrics and dashboards. Alerts fire when:

- Availability < 99.5% over 5 minutes
- p95 latency > 2x target for 10 minutes
- Error rate > 2x target for 5 minutes

## Review Cycle

SLOs reviewed quarterly. Adjustments require sign-off from engineering and product leads.
