# Acme Information Security Policy

## Purpose

This policy establishes the framework for protecting Acme's information assets and ensuring compliance with regulatory requirements.

## Scope

Applies to all employees, contractors, and third parties with access to Acme information systems.

## Data Classification

### Public
Information approved for public release (marketing materials, public docs).

### Internal
Internal business information not for external disclosure (handbooks, policies).

### Confidential
Sensitive business information (financials, customer data, roadmaps).

### Restricted
Highly sensitive information (PII, credentials, encryption keys, legal matters).

## Access Control

### Principle of Least Privilege
Access granted on need-to-know basis. Regular access reviews quarterly.

### Authentication
- MFA required for all external access
- Password policy: 12+ chars, rotated annually
- Service accounts use short-lived tokens

### Authorization
- Role-based access control (RBAC)
- Attribute-based access control (ABAC) for data
- Just-in-time access for elevated privileges

## Data Protection

### Encryption
- **At Rest**: AES-256 for all databases and file storage
- **In Transit**: TLS 1.3 minimum
- **Key Management**: AWS KMS / HashiCorp Vault

### Data Retention
- Customer data: 7 years after contract end
- Logs: 1 year hot, 7 years cold
- Backups: 30 days incremental, 1 year annual

### Data Loss Prevention
- DLP policies on email and cloud storage
- No PII in logs or non-production environments
- Automated scanning for secrets in code

## Incident Response

### Classification
- **SEV-1**: Active breach, customer data exposed
- **SEV-2**: Vulnerability with exploit potential
- **SEV-3**: Policy violation, no immediate threat

### Response Process
1. Detect & Alert
2. Triage & Classify
3. Contain & Eradicate
4. Recover & Restore
5. Post-Incident Review

### Notification
- SEV-1: CISO, Legal, CEO within 1 hour
- Customers: Within 24 hours if data affected
- Regulators: Per GDPR/CCPA requirements

## Compliance

### Standards
- SOC 2 Type II
- ISO 27001
- GDPR
- CCPA

### Audits
- Annual third-party penetration test
- Quarterly internal vulnerability scans
- Continuous compliance monitoring

## Training

### Mandatory
- Annual security awareness (all employees)
- Secure coding (engineers)
- Incident response (on-call)

### Specialized
- Privacy engineering (product)
- Threat modeling (architects)
