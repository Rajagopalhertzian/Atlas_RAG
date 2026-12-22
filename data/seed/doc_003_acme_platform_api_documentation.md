# Acme Platform API Reference

## Base URL

```
Production:  https://api.acme.com/v1
Staging:     https://api-staging.acme.com/v1
Development: http://localhost:8000/v1
```

## Authentication

All API requests require a Bearer token in the Authorization header:

```
Authorization: Bearer <access_token>
```

Tokens are obtained via OAuth 2.0 or JWT issued by Acme Auth Service.

## Rate Limits

| Tier | Requests/Minute | Requests/Day |
|------|-----------------|--------------|
| Free | 10 | 1,000 |
| Pro | 300 | 500,000 |
| Enterprise | 1,000 | Unlimited |

Exceeding limits returns HTTP 429 with Retry-After header.

## Endpoints

### Documents

#### Upload Document
```
POST /v1/documents
Content-Type: multipart/form-data

Fields:
- file: (binary) Document file
- acl_principals: (string) JSON array of principals
- metadata: (string) JSON object
```

Response: 201 Created with document object.

#### List Documents
```
GET /v1/documents?limit=100&offset=0&status=indexed
```

Response: 200 OK with paginated document list.

#### Get Document
```
GET /v1/documents/{document_id}
```

Response: 200 OK with document details.

#### Delete Document
```
DELETE /v1/documents/{document_id}
```

Response: 204 No Content.

### Chat

#### Send Message (Streaming)
```
POST /v1/chat
Content-Type: application/json

{
  "message": "What is the remote work policy?",
  "session_id": "optional-uuid",
  "stream": true
}
```

Response: Server-Sent Events stream with chunks:
```
data: {"type": "token", "content": "Based on the handbook, "}
data: {"type": "token", "content": "employees may work remotely "}
data: {"type": "citation", "citations": [...]}
data: {"type": "done", "session_id": "uuid"}
```

#### Send Message (Non-Streaming)
```
POST /v1/chat
Content-Type: application/json

{
  "message": "What is the remote work policy?",
  "stream": false
}
```

Response: 200 OK with complete answer and citations.

### Tenants

#### Create Tenant
```
POST /v1/tenants
Content-Type: application/json

{
  "id": "acme",
  "name": "Acme Corp",
  "display_name": "Acme Corporation",
  "tier": "pro"
}
```

#### Get Tenant
```
GET /v1/tenants/{tenant_id}
```

#### Update Tenant
```
PATCH /v1/tenants/{tenant_id}
```

#### List Tenants
```
GET /v1/tenants?limit=100&offset=0
```

### Health

#### Liveness
```
GET /healthz
```
Response: 200 OK { "status": "healthy" }

#### Readiness
```
GET /readyz
```
Response: 200 OK { "status": "ready", "checks": {...} }

## Error Responses

All errors follow RFC 7807 Problem Details:

```json
{
  "type": "https://api.acme.com/errors/validation-error",
  "title": "Validation Error",
  "status": 400,
  "detail": "Invalid request body",
  "instance": "/v1/documents",
  "errors": [
    { "field": "file", "message": "File is required" }
  ]
}
```

## Webhooks

### Document Indexed
```json
{
  "event": "document.indexed",
  "timestamp": "2024-01-15T10:30:00Z",
  "tenant_id": "acme",
  "data": {
    "document_id": "uuid",
    "status": "indexed",
    "chunks": 42
  }
}
```

### Ingestion Failed
```json
{
  "event": "ingestion.failed",
  "timestamp": "2024-01-15T10:30:00Z",
  "tenant_id": "acme",
  "data": {
    "document_id": "uuid",
    "error": "Unsupported file format",
    "stage": "parse"
  }
}
```
