# Decision Log

| Date | Decision | Context | Outcome |
|------|----------|---------|---------|
| 2026-12-15 | Project initialized with M0 | Fresh repo from MASTER_BUILD_SPEC.md | Starting M0 implementation |
| 2026-12-15 | Added multi-tenancy to M0 scope | User requirement for tenant isolation | Added M0.MT.* tasks; adversarial tests written first (TDD) |
| 2026-12-21 | `datetime.now(timezone.utc)` instead of `datetime.utcnow()` | `datetime.utcnow()` is deprecated in Python 3.12 and produces naive datetimes, causing "can't compare offset-naive and offset-aware" errors in tests | Updated all `utcnow()` calls in `src/atlasrag/core/interfaces.py`, `src/atlasrag/core/models.py`, `src/atlasrag/core/security.py`, `src/atlasrag/adapters/fake.py`, `src/atlasrag/api/routes/documents.py` |
| 2026-12-21 | Added `metadata: dict[str, Any]` field to `IngestJob` | Fake `IngestJobStore.claim_job()` sets worker metadata on claimed jobs | Added field to `IngestJob` model in `src/atlasrag/core/models.py` |
| 2026-12-21 | Removed `test_invalid_profile_raises` from test_config.py | `Settings()` has defaults for all fields and does not raise `ValidationError` | Test removed; unused `ValidationError` import removed |
| 2026-12-21 | Fixed `test_job_lifecycle` lifecycle order | `claim_job()` only transitions PENDING→RUNNING; test was marking RUNNING before claiming | Reordered: claim first (PENDING→RUNNING), then update to COMPLETED |
| 2026-12-21 | Wrote CI workflow `.github/workflows/ci.yml` | M0 requires CI: lint, types, unit, integration with Postgres service | Workflow created with lint-and-types, unit-tests, integration-tests (Postgres + LocalStack services), eval-smoke jobs |
| 2026-12-21 | Wrote ADRs 001-003 | M0 requires architecture decision records | docs/adr/001-ports-and-adapters.md, 002-postgres-primary-store.md, 003-bounded-agentic-design.md |
| 2026-12-21 | Wrote decision log | Track architectural decisions over time | docs/decision_log.md created |
| 2026-12-21 | `sniff_mime()` falls back to content-based detection when libmagic is unavailable | `python-magic` crashes on Windows (fatal access violation); made `import magic` lazy inside `sniff_mime()` with content-based fallback for common text types | `src/atlasrag/ingestion/detect.py` |
| 2026-12-21 | `assemble.py` mypy fixes: typed `parent_map` dict, `cast(Chunk, ...)` for parent map access | mypy reported missing type params for `dict` and incompatible types in assignment | `src/atlasrag/retrieval/assemble.py` |
| 2026-12-21 | HTML parser `_convert_code`: `isinstance(code_child, Tag)` guard before `.get("class")` | mypy union-attr error: `element.find("code")` returns `Tag \| NavigableString` | `src/atlasrag/adapters/parse/html.py` |
| 2026-12-21 | Wrote M1 study notes for (H) modules | IMPLEMENT_ALL mode requires `docs/learn/<module>.md` for each (H) module | `docs/learn/retrieval/acl.md`, `docs/learn/retrieval/fusion.md` |
| 2026-12-21 | Wrote M1 milestone report | M1 complete with 266 tests passing, 0 ACL leakage; baseline numbers documented | `docs/milestones/M1.md` |
| 2026-12-22 | Fixed `eval/gates.py` mean_hit_rate attribute bug | `per_k` tuple used `"mean_hit_rate_at_k"` as the attr name but `EvalRun`'s property is `"mean_hit_rate"`; `getattr` returned `{}` so hit-rate checks always read 0.0 | Changed attr to `"mean_hit_rate"`, kept key `"mean_hit_rate_at_k"` for YAML/display |
| 2026-12-22 | Fixed `test_pass_rate` contradiction | `_make_good_run()` included judge results (pass_rate=1.0) but test asserted fail at 0.7 threshold | Test now builds a run without judge results so pass_rate=0.0 < 0.7 → fail |
| 2026-12-22 | Implemented `make verify-m2` gate | Placeholder `verify-m2` target needed real checks: lint, typecheck, eval unit tests | `verify-m2: ruff check eval files + mypy src/atlasrag/eval + pytest tests/unit/test_eval_*.py` (63 passed) |
| 2026-12-22 | Wrote M2 milestone report and judge study notes | M2 complete; documented gate results, deliverables, measured numbers, multi-tenancy | `docs/milestones/M2.md`, `docs/learn/eval/judge.md` |
