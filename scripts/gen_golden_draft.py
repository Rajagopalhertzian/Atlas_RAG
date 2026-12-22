"""Generate the draft golden evaluation dataset.

Produces data/golden/golden_v1.jsonl with 120+ query items across all 9
Acme seed documents, with varying difficulty, category, and ACL requirements.

Each JSONL item:
  id: unique query id
  query: natural language question
  tenant_id: tenant scope
  expected_relevant_docs: document file names expected to contain the answer
  acl_principals: principals required to access the relevant docs
  difficulty: easy | medium | hard
  category: question category
"""

from __future__ import annotations

import json
from pathlib import Path

SEED_DOCS = [
    {
        "file": "doc_000_acme_employee_handbook.md",
        "title": "Acme Employee Handbook",
        "tenant_id": "acme",
        "acl_principals": ["public", "role:employee", "role:hr"],
        "department": "HR",
    },
    {
        "file": "doc_001_engineering_standards_and_best_practices.md",
        "title": "Engineering Standards and Best Practices",
        "tenant_id": "acme",
        "acl_principals": ["public", "role:engineer", "role:tech-lead"],
        "department": "Engineering",
    },
    {
        "file": "doc_002_acme_information_security_policy.md",
        "title": "Acme Information Security Policy",
        "tenant_id": "acme",
        "acl_principals": ["role:security", "role:admin", "role:legal"],
        "department": "Security",
    },
    {
        "file": "doc_003_acme_platform_api_documentation.md",
        "title": "Acme Platform API Documentation",
        "tenant_id": "acme",
        "acl_principals": ["public", "role:developer", "role:api-user"],
        "department": "Engineering",
    },
    {
        "file": "doc_004_incident_response_runbook.md",
        "title": "Incident Response Runbook",
        "tenant_id": "acme",
        "acl_principals": ["role:security", "role:oncall", "role:engineering-lead"],
        "department": "Security",
    },
    {
        "file": "doc_005_product_roadmap_q1_2024.md",
        "title": "Product Roadmap Q1 2024",
        "tenant_id": "acme",
        "acl_principals": ["role:product", "role:engineering-lead", "role:exec"],
        "department": "Product",
    },
    {
        "file": "doc_006_new_employee_onboarding_checklist.md",
        "title": "New Employee Onboarding Checklist",
        "tenant_id": "acme",
        "acl_principals": ["public", "role:employee", "role:manager", "role:hr"],
        "department": "HR",
    },
    {
        "file": "doc_007_aws_vpc_architecture.md",
        "title": "AWS VPC Architecture",
        "tenant_id": "acme",
        "acl_principals": ["role:platform", "role:security", "role:devops"],
        "department": "Platform",
    },
    {
        "file": "doc_008_database_schema_reference.md",
        "title": "Database Schema Reference",
        "tenant_id": "acme",
        "acl_principals": ["role:engineer", "role:platform", "role:dba"],
        "department": "Engineering",
    },
]

QUESTIONS_PER_DOC = 14  # 9 docs x 14 = 126 items


def _q(
    qid: str,
    query: str,
    doc: dict,
    difficulty: str,
    category: str,
) -> dict:
    return {
        "id": qid,
        "query": query,
        "tenant_id": doc["tenant_id"],
        "expected_relevant_docs": [doc["file"]],
        "acl_principals": doc["acl_principals"],
        "difficulty": difficulty,
        "category": category,
    }


def generate() -> list[dict]:
    items: list[dict] = []

    # ---- doc_000: Employee Handbook ----
    d = SEED_DOCS[0]
    items += [
        _q("q_000_01", "What is the remote work policy at Acme?", d, "easy", "policy"),
        _q("q_000_02", "How many days of PTO do employees get per year?", d, "easy", "benefits"),
        _q("q_000_03", "What is the parental leave policy?", d, "easy", "benefits"),
        _q("q_000_04", "What is the 401(k) matching percentage?", d, "easy", "benefits"),
        _q("q_000_05", "What does the code of conduct require of employees?", d, "medium", "conduct"),
        _q("q_000_06", "What is the annual learning budget per employee?", d, "easy", "benefits"),
        _q("q_000_07", "When are annual performance reviews conducted?", d, "easy", "policy"),
        _q("q_000_08", "What data protection requirements apply to customer data?", d, "medium", "security"),
        _q("q_000_09", "Is multi-factor authentication required for external access?", d, "easy", "security"),
        _q("q_000_10", "How many company holidays are provided per year?", d, "easy", "benefits"),
        _q("q_000_11", "What are the equal opportunity employment commitments?", d, "medium", "policy"),
        _q("q_000_12", "How many days per week can employees work remotely?", d, "easy", "policy"),
        _q("q_000_13", "What is included in the comprehensive health insurance coverage?", d, "medium", "benefits"),
        _q("q_000_14", "Who is covered under the equal opportunity policy?", d, "hard", "policy"),
    ]

    # ---- doc_001: Engineering Standards ----
    d = SEED_DOCS[1]
    items += [
        _q("q_001_01", "What is the primary backend technology stack?", d, "easy", "architecture"),
        _q("q_001_02", "Which frontend framework does Acme use?", d, "easy", "architecture"),
        _q("q_001_03", "What is the minimum unit test coverage requirement?", d, "easy", "testing"),
        _q("q_001_04", "How many approvals are required for a PR merge?", d, "easy", "process"),
        _q("q_001_05", "What database migration tool does Acme use?", d, "easy", "architecture"),
        _q("q_001_06", "What are the API design principles?", d, "medium", "architecture"),
        _q("q_001_07", "Which container orchestration platform is used?", d, "easy", "infrastructure"),
        _q("q_001_08", "What are the branching strategy conventions?", d, "medium", "process"),
        _q("q_001_09", "What commit message format is required?", d, "easy", "process"),
        _q("q_001_10", "What monitoring tools are used in the infrastructure?", d, "medium", "infrastructure"),
        _q("q_001_11", "What RBAC model is used for authorization?", d, "medium", "security"),
        _q("q_001_12", "What are the code review requirements?", d, "medium", "process"),
        _q("q_001_13", "What soft delete policy applies to database records?", d, "hard", "architecture"),
        _q("q_001_14", "Which search technologies are supported?", d, "easy", "architecture"),
    ]

    # ---- doc_002: Information Security Policy ----
    d = SEED_DOCS[2]
    items += [
        _q("q_002_01", "What are the four data classification levels?", d, "easy", "security"),
        _q("q_002_02", "What encryption standard is used for data at rest?", d, "easy", "security"),
        _q("q_002_03", "Is MFA required for all external access?", d, "easy", "security"),
        _q("q_002_04", "What is the SEV-1 incident classification?", d, "easy", "incident"),
        _q("q_002_05", "How long is customer data retained after contract end?", d, "medium", "compliance"),
        _q("q_002_06", "What compliance standards does Acme adhere to?", d, "medium", "compliance"),
        _q("q_002_07", "What is the principle of least privilege?", d, "hard", "security"),
        _q("q_002_08", "What are the password policy requirements?", d, "easy", "security"),
        _q("q_002_09", "Who must be notified within 1 hour for SEV-1 incidents?", d, "medium", "incident"),
        _q("q_002_10", "What encryption is used for data in transit?", d, "easy", "security"),
        _q("q_002_11", "How often are access reviews conducted?", d, "easy", "security"),
        _q("q_002_12", "What is the data retention period for logs?", d, "medium", "compliance"),
        _q("q_002_13", "What training is mandatory for all employees annually?", d, "easy", "training"),
        _q("q_002_14", "Which regulators does Acme report to per GDPR/CCPA?", d, "hard", "compliance"),
    ]

    # ---- doc_003: Platform API Documentation ----
    d = SEED_DOCS[3]
    items += [
        _q("q_003_01", "What API version prefix is used for versioned endpoints?", d, "easy", "api"),
        _q("q_003_02", "What authentication method does the platform API use?", d, "medium", "api"),
        _q("q_003_03", "What error response format does the API use?", d, "medium", "api"),
        _q("q_003_04", "What is the OpenAPI specification version?", d, "easy", "api"),
        _q("q_003_05", "How are rate limits communicated to API clients?", d, "medium", "api"),
        _q("q_003_06", "What HTTP methods are supported by the API?", d, "easy", "api"),
        _q("q_003_07", "How is API versioning handled?", d, "medium", "api"),
        _q("q_003_08", "What documentation format is used for API specs?", d, "easy", "api"),
        _q("q_003_09", "How are consistent error responses structured?", d, "medium", "api"),
        _q("q_003_10", "What tools generate the API documentation?", d, "hard", "api"),
        _q("q_003_11", "What is the base URL pattern for API endpoints?", d, "easy", "api"),
        _q("q_003_12", "How are API deprecations communicated?", d, "hard", "api"),
        _q("q_003_13", "What SDKs are available for the platform API?", d, "hard", "api"),
        _q("q_003_14", "How is API security enforced?", d, "medium", "security"),
    ]

    # ---- doc_004: Incident Response Runbook ----
    d = SEED_DOCS[4]
    items += [
        _q("q_004_01", "What is the SEV-1 response time?", d, "easy", "incident"),
        _q("q_004_02", "Who is the primary Incident Commander?", d, "easy", "incident"),
        _q("q_004_03", "What are the immediate actions for a SEV-1 data breach?", d, "medium", "incident"),
        _q("q_004_04", "Which tool is used for alerting incidents?", d, "easy", "incident"),
        _q("q_004_05", "What is the SEV-2 response time?", d, "easy", "incident"),
        _q("q_004_06", "What is included in a post-incident review?", d, "medium", "incident"),
        _q("q_004_07", "Who handles communications during an incident?", d, "easy", "incident"),
        _q("q_004_08", "What is the SEV-3 response time?", d, "easy", "incident"),
        _q("q_004_09", "What chat platform is used for incident coordination?", d, "easy", "incident"),
        _q("q_004_10", "What are the long-term actions after a data breach?", d, "hard", "incident"),
        _q("q_004_11", "How are database performance incidents diagnosed?", d, "medium", "incident"),
        _q("q_004_12", "What notification methods are used for customers?", d, "medium", "incident"),
        _q("q_004_13", "Who is the backup Incident Commander?", d, "easy", "incident"),
        _q("q_004_14", "What steps are taken to contain a SEV-1 incident?", d, "hard", "incident"),
    ]

    # ---- doc_005: Product Roadmap Q1 2024 ----
    d = SEED_DOCS[5]
    items += [
        _q("q_005_01", "What are the top product priorities for Q1 2024?", d, "medium", "product"),
        _q("q_005_02", "Which quarter does the product roadmap cover?", d, "easy", "product"),
        _q("q_005_03", "What new features are planned for launch?", d, "medium", "product"),
        _q("q_005_04", "Who are the key stakeholders for the roadmap?", d, "hard", "product"),
        _q("q_005_05", "What is the timeline for Q1 product launches?", d, "medium", "product"),
        _q("q_005_06", "Which teams own the Q1 initiatives?", d, "hard", "product"),
        _q("q_005_07", "What are the success metrics for Q1?", d, "hard", "product"),
        _q("q_005_08", "What is the classification of the product roadmap?", d, "easy", "security"),
        _q("q_005_09", "Which roles can access the product roadmap?", d, "easy", "security"),
        _q("q_005_10", "What are the major product themes for 2024?", d, "medium", "product"),
        _q("q_005_11", "How does the roadmap align with engineering capacity?", d, "hard", "product"),
        _q("q_005_12", "What risks are identified for Q1 delivery?", d, "hard", "product"),
        _q("q_005_13", "Which customers are targeted by Q1 features?", d, "hard", "product"),
        _q("q_005_14", "How often is the roadmap reviewed?", d, "medium", "process"),
    ]

    # ---- doc_006: Onboarding Checklist ----
    d = SEED_DOCS[6]
    items += [
        _q("q_006_01", "What is included in the new employee onboarding checklist?", d, "easy", "hr"),
        _q("q_006_02", "What equipment setup is required on day one?", d, "easy", "hr"),
        _q("q_006_03", "Who can access the onboarding checklist?", d, "easy", "security"),
        _q("q_006_04", "What are the first-day onboarding steps?", d, "medium", "hr"),
        _q("q_006_05", "What access provisions are needed for new hires?", d, "medium", "hr"),
        _q("q_006_06", "What is the manager's role in onboarding?", d, "medium", "hr"),
        _q("q_006_07", "What documentation must new employees sign?", d, "hard", "hr"),
        _q("q_006_08", "How long does the onboarding process take?", d, "medium", "hr"),
        _q("q_006_09", "What training is assigned during onboarding?", d, "medium", "hr"),
        _q("q_006_10", "Who approves equipment requests for new hires?", d, "hard", "hr"),
        _q("q_006_11", "What is the onboarding buddy system?", d, "medium", "hr"),
        _q("q_006_12", "How are access rights provisioned for new employees?", d, "hard", "security"),
        _q("q_006_13", "What orientation sessions are scheduled?", d, "easy", "hr"),
        _q("q_006_14", "What documents are provided to new employees on day one?", d, "medium", "hr"),
    ]

    # ---- doc_007: AWS VPC Architecture ----
    d = SEED_DOCS[7]
    items += [
        _q("q_007_01", "What is the CIDR block of the main production VPC?", d, "easy", "architecture"),
        _q("q_007_02", "Which AWS region hosts the production VPC?", d, "easy", "architecture"),
        _q("q_007_03", "How many availability zones are used?", d, "easy", "architecture"),
        _q("q_007_04", "What is the purpose of public subnets?", d, "easy", "architecture"),
        _q("q_007_05", "Which VPC endpoints are gateway type?", d, "medium", "architecture"),
        _q("q_007_06", "How is internet egress handled from private subnets?", d, "medium", "architecture"),
        _q("q_007_07", "What security group rules apply to the ALB?", d, "medium", "security"),
        _q("q_007_08", "Which ports are open on the data security group?", d, "medium", "security"),
        _q("q_007_09", "What is the CIDR of the shared services VPC?", d, "easy", "architecture"),
        _q("q_007_10", "How are VPC flow logs used for security analysis?", d, "hard", "security"),
        _q("q_007_11", "What is the disaster recovery region for the VPC?", d, "medium", "architecture"),
        _q("q_007_12", "How are private DNS zones configured?", d, "hard", "architecture"),
        _q("q_007_13", "What NAT Gateway configuration is used?", d, "medium", "architecture"),
        _q("q_007_14", "Which subnets host RDS and ElastiCache?", d, "easy", "architecture"),
    ]

    # ---- doc_008: Database Schema Reference ----
    d = SEED_DOCS[8]
    items += [
        _q("q_008_01", "What tables are in the database schema?", d, "easy", "architecture"),
        _q("q_008_02", "How is row-level security implemented for multi-tenancy?", d, "hard", "security"),
        _q("q_008_03", "What is the tenant_id column used for?", d, "easy", "architecture"),
        _q("q_008_04", "Which tables have soft delete columns?", d, "medium", "architecture"),
        _q("q_008_05", "What indexes exist for query performance?", d, "medium", "architecture"),
        _q("q_008_06", "How are documents and chunks related in the schema?", d, "hard", "architecture"),
        _q("q_008_07", "What roles can access the database schema reference?", d, "easy", "security"),
        _q("q_008_08", "How is the ACL stored on chunks?", d, "hard", "security"),
        _q("q_008_09", "What is the index_meta table used for?", d, "medium", "architecture"),
        _q("q_008_10", "How does RLS prevent cross-tenant data leakage?", d, "hard", "security"),
        _q("q_008_11", "What are the required columns on the chunks table?", d, "medium", "architecture"),
        _q("q_008_12", "How are embeddings stored in the database?", d, "medium", "architecture"),
        _q("q_008_13", "What is the purpose of the ingest_jobs table?", d, "medium", "architecture"),
        _q("q_008_14", "How does the cost ledger track per-tenant spending?", d, "hard", "architecture"),
    ]

    # Cross-document and multi-tenant questions
    items += [
        _q("q_xd_01", "What security policies apply to all Acme employees?", SEED_DOCS[0], "medium", "security"),
        _q("q_xd_02", "How does Acme handle incident response across severity levels?", SEED_DOCS[4], "medium", "incident"),
        _q("q_xd_03", "What are the engineering standards for security and access control?", SEED_DOCS[1], "medium", "security"),
        _q("q_xd_04", "Which documents describe multi-tenant data isolation?", SEED_DOCS[7], "hard", "security"),
        _q("q_xd_05", "What is the onboarding process for new security engineers?", SEED_DOCS[6], "hard", "hr"),
        _q("q_xd_06", "How does Acme protect customer data across all systems?", SEED_DOCS[2], "hard", "security"),
        _q("q_xd_07", "What is the incident escalation path for SEV-1?", SEED_DOCS[4], "easy", "incident"),
        _q("q_xd_08", "Which teams are responsible for the AWS VPC architecture?", SEED_DOCS[7], "medium", "architecture"),
        _q("q_xd_09", "What database tables support the RAG ingestion pipeline?", SEED_DOCS[8], "hard", "architecture"),
        _q("q_xd_10", "How are API endpoints secured and authenticated?", SEED_DOCS[3], "medium", "security"),
    ]

    return items


def main() -> None:
    out_dir = Path("data/golden")
    out_dir.mkdir(parents=True, exist_ok=True)

    items = generate()

    # Sort by id for deterministic output
    items.sort(key=lambda x: x["id"])

    out_path = out_dir / "golden_v1.jsonl"
    with open(out_path, "w", encoding="utf-8") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    print(f"Generated {len(items)} golden items -> {out_path}")


if __name__ == "__main__":
    main()
