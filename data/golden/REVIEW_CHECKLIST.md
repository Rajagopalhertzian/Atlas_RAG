# Golden Dataset Review Checklist

**File:** `data/golden/golden_v1.jsonl`
**Total items:** 136
**Purpose:** Human review of draft golden queries before they are used in evaluation.

---

## Review Criteria

Each golden item should be checked for:

- [ ] **Query clarity:** The question is unambiguous and answerable from the seed corpus.
- [ ] **Relevance correctness:** The `expected_relevant_docs` list correctly identifies documents containing the answer.
- [ ] **ACL correctness:** The `acl_principals` match the document's actual access control requirements.
- [ ] **Tenant scoping:** `tenant_id` is correct ("acme" for all seed documents).
- [ ] **Difficulty appropriateness:** easy/medium/hard reflects the complexity of retrieval and reasoning.
- [ ] **Category accuracy:** The category tag correctly describes the question type.
- [ ] **ID uniqueness:** Each `id` is unique across the file.
- [ ] **No duplicate queries:** No two items ask the same question in different words.

---

## Per-Document Coverage

| Document | Items | Difficulty Mix | Categories |
|---|---|---|---|
| doc_000 Employee Handbook | 14 | easy/medium/hard | policy, benefits, conduct, security |
| doc_001 Engineering Standards | 14 | easy/medium/hard | architecture, testing, process, infrastructure |
| doc_002 InfoSec Policy | 14 | easy/medium/hard | security, compliance, incident, training |
| doc_003 API Documentation | 14 | easy/medium/hard | api, security |
| doc_004 Incident Runbook | 14 | easy/medium/hard | incident |
| doc_005 Product Roadmap | 14 | easy/medium/hard | product, security, process |
| doc_006 Onboarding Checklist | 14 | easy/medium/hard | hr, security |
| doc_007 AWS VPC Architecture | 14 | easy/medium/hard | architecture, security |
| doc_008 Database Schema | 14 | easy/medium/hard | architecture, security |
| Cross-document | 10 | easy/medium/hard | security, incident, hr, architecture |

---

## Reviewer Sign-off

| Reviewer | Date | Approved | Notes |
|---|---|---|---|
| | | [ ] Yes [ ] No | |
| | | [ ] Yes [ ] No | |

---

## Next Steps After Review

1. Fix any incorrect `expected_relevant_docs` or `acl_principals`.
2. Re-run `scripts/gen_golden_draft.py` to regenerate.
3. Use `data/golden/golden_v1.jsonl` with `eval/runners.py` for M2 evaluation.
4. Create human calibration set (50 items) with expert relevance judgments.
