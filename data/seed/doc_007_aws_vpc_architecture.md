# Acme AWS VPC Architecture

## Overview

This document describes the network architecture for Acme's AWS deployment.

## VPC Design

### Main VPC (Production)
- **CIDR**: 10.0.0.0/16
- **Region**: us-east-1
- **AZs**: us-east-1a, us-east-1b, us-east-1c

### Subnets

| Name | CIDR | AZ | Type | Purpose |
|------|------|-----|------|---------|
| public-1a | 10.0.0.0/20 | us-east-1a | Public | ALB, NAT Gateway |
| public-1b | 10.0.16.0/20 | us-east-1b | Public | ALB, NAT Gateway |
| public-1c | 10.0.32.0/20 | us-east-1c | Public | ALB, NAT Gateway |
| private-app-1a | 10.0.64.0/19 | us-east-1a | Private | Application (ECS/EKS) |
| private-app-1b | 10.0.96.0/19 | us-east-1b | Private | Application (ECS/EKS) |
| private-app-1c | 10.0.128.0/19 | us-east-1c | Private | Application (ECS/EKS) |
| private-data-1a | 10.0.160.0/19 | us-east-1a | Private | RDS, ElastiCache |
| private-data-1b | 10.0.192.0/19 | us-east-1b | Private | RDS, ElastiCache |
| private-data-1c | 10.0.224.0/19 | us-east-1c | Private | RDS, ElastiCache |

## Connectivity

### Internet Access
- **Ingress**: Application Load Balancer in public subnets
- **Egress**: NAT Gateways in public subnets (one per AZ)

### VPC Endpoints (Gateway)
- S3: com.amazonaws.us-east-1.s3
- DynamoDB: com.amazonaws.us-east-1.dynamodb

### VPC Endpoints (Interface)
- ECR: com.amazonaws.us-east-1.ecr.api
- ECR DKR: com.amazonaws.us-east-1.ecr.dkr
- CloudWatch: com.amazonaws.us-east-1.logs
- CloudWatch Metrics: com.amazonaws.us-east-1.monitoring
- X-Ray: com.amazonaws.us-east-1.xray
- Secrets Manager: com.amazonaws.us-east-1.secretsmanager
- KMS: com.amazonaws.us-east-1.kms
- SQS: com.amazonaws.us-east-1.sqs
- Step Functions: com.amazonaws.us-east-1.states

### Peering
- **Shared Services VPC**: 10.1.0.0/16 (Security, DNS, Monitoring)
- **Data Lake VPC**: 10.2.0.0/16 (Analytics, ML)

## Security

### Network ACLs
- **Public Subnets**: Allow HTTP/HTTPS in, ephemeral ports out
- **Private App**: Allow from ALB SG, deny all else
- **Private Data**: Allow from App SG on specific ports (5432, 6379)

### Security Groups

#### ALB SG
- Inbound: 443 from 0.0.0.0/0
- Outbound: 443 to App SG

#### App SG
- Inbound: 443 from ALB SG, 8080 from App SG (service mesh)
- Outbound: 443 to Data SG, 443 to VPC Endpoints, 53 to VPC DNS

#### Data SG
- Inbound: 5432 from App SG, 6379 from App SG
- Outbound: None

### Flow Logs
- Enabled for all subnets
- Destination: CloudWatch Logs + S3 (90 day retention)
- Filter: REJECT traffic for security analysis

## DNS

### Private Hosted Zones
- `internal.acme.com` - Internal services
- `data.acme.com` - Database endpoints
- `cache.acme.com` - Redis endpoints

### Resolver Rules
- Forward `corp.acme.com` to on-prem AD (via Direct Connect)
- Forward `aws.acme.com` to Route 53 Resolver

## Monitoring

### VPC Flow Logs Analysis
- Athena queries on S3 exports
- Alert on: REJECT to data subnets, unusual port access

### Network Metrics
- NAT Gateway bytes/packets
- ALB target response time
- VPC Endpoint latency

## Disaster Recovery

### Backup VPC (us-west-2)
- Identical CIDR structure
- Pilot light: NAT GWs, VPC Endpoints
- RDS cross-region replica
- S3 cross-region replication

### Failover Procedure
1. Promote RDS replica
2. Update Route 53 health checks
3. Scale ASG in backup region
4. Validate application health
