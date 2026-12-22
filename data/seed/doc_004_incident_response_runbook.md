# Incident Response Runbook

## Overview

This runbook provides step-by-step procedures for responding to security and operational incidents at Acme.

## Severity Levels

| Level | Definition | Response Time | Escalation |
|-------|------------|---------------|------------|
| SEV-1 | Customer-facing outage, data breach | 15 min | CTO, CISO, Legal |
| SEV-2 | Degraded performance, partial outage | 30 min | Engineering Lead |
| SEV-3 | Minor issue, workaround exists | 2 hours | On-call Engineer |

## SEV-1: Data Breach Response

### Immediate Actions (0-15 min)

1. **Acknowledge Alert**
   - Page on-call security engineer
   - Create incident channel (#incident-YYYYMMDD-XXX)
   - Assign Incident Commander

2. **Contain**
   - Identify affected systems
   - Isolate compromised accounts/systems
   - Preserve evidence (snapshots, logs)

3. **Assess**
   - Determine data exposed
   - Identify attack vector
   - Estimate number of affected customers

### Short-term Actions (15 min - 4 hours)

4. **Notify Leadership**
   - CISO briefs CEO/Legal
   - Prepare customer notification draft
   - Engage external IR firm if needed

5. **Investigate**
   - Forensic analysis of affected systems
   - Review access logs
   - Identify root cause

6. **Remediate**
   - Patch vulnerabilities
   - Rotate compromised credentials
   - Deploy additional monitoring

### Long-term Actions (4 hours - 7 days)

7. **Customer Notification**
   - Send breach notification per GDPR/CCPA
   - Provide credit monitoring if PII exposed
   - Update status page

8. **Post-Incident Review**
   - Root cause analysis (5 Whys)
   - Action items with owners and deadlines
   - Update runbooks and defenses

## SEV-2: Service Degradation

### Common Scenarios

#### Database Performance
1. Check pg_stat_activity for long queries
2. Identify missing indexes
3. Consider read replica promotion
4. Scale up read pool

#### High Error Rate
1. Check error logs for patterns
2. Check recent deployments
3. Rollback if deployment-related
4. Add circuit breakers

#### Queue Backlog
1. Check consumer health
2. Scale consumers horizontally
3. Check for poison messages
4. Increase visibility timeout

## Communication Templates

### Internal Slack
```
🚨 INCIDENT DECLARED: SEV-{1|2|3}
Title: {brief description}
Commander: @{user}
Channel: #{incident-channel}
Started: {timestamp}
Impact: {customer-facing? data?}
```

### Customer Status Page
```
Title: {Service} Degradation
Status: Investigating | Identified | Monitoring | Resolved
Message: We are investigating reports of {issue}. {Workaround if any}.
Next Update: {time}
```

## Contacts

| Role | Primary | Backup |
|------|---------|--------|
| Incident Commander | Security Lead | Engineering Lead |
| Communications | VP Engineering | CTO |
| Legal | General Counsel | Outside Counsel |
| Customer Success | CS Director | CS Manager |

## Tools

- **Alerting**: PagerDuty
- **Chat**: Slack (#incidents)
- **Docs**: Confluence (runbooks)
- **Status**: status.acme.com
- **Logs**: Loki/Grafana
- **Traces**: Jaeger
- **Metrics**: Prometheus/Grafana
