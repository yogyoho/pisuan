# Regulation Library Processing Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Move regulation enrichment from synchronous single-file processing to governed, cancellable, observable batch processing.

**Architecture:** Persist worker/task fields on each `regulation_enrich_runs` row, enqueue one durable `regulation_enrich` task per standard document, and expose batch creation, progress, and cancellation through API and the processing page. Existing `standard_indicators`, Neo4j graph writing, and expert row protection remain downstream owners.

**Tech Stack:** FastAPI, SQLAlchemy/asyncpg, PostgreSQL, existing Tasker/worker registry, Vue 3 + Ant Design Vue, Playwright + Chrome.

**Spec:** `docs/superpowers/specs/2026-11-20-regulation-library-processing-redesign-design.md`

## Global Constraints

- Standard KB is globally bound through `system_options.regulation_library_kb_id`; API must not silently query another KB.
- Enrichment must not overwrite `standard_indicators.source='expert'` rows.
- Same `kb_id + doc_code` cannot have two concurrent pending runs.
- Pending runs older than 30 minutes are reconciled as failed with reason “加工进程中断或超过 30 分钟未收敛”.
- Worker cancellation converges the matching run to `canceled`; unexpected failure converges to `failed`.
- Page and API remain admin-only.

---

### Task 1: Extend run persistence for worker execution

**Files:**
- Modify: `backend/package/pisuan/extensions/regulation_library/models.py`
- Modify: `backend/package/pisuan/extensions/regulation_library/enrichment_service.py`
- Test: `backend/test/integration/storage/test_regulation_enrich_run_task_fields.py`

**Interfaces:**
- Produces columns: `task_id`, `stage`, `progress`, `processed_tables`, `total_tables`, `input_hash`, `canceled_at`, `cancel_reason`, `partial_summary`.
- Produces service methods:
  - `attach_enrich_run_task(run_id, *, task_id, stage, total_tables, input_hash)`
  - `update_enrich_run_progress(run_id, *, stage, progress, processed_tables)`
  - `get_enrich_run_by_task_id(task_id)`
  - `delete_enrich_run(run_id)`

- [ ] Write integration test `test_enrich_run_supports_worker_task_fields`. It calls `start_enrich_run`, calls `attach_enrich_run_task`, queries PostgreSQL, and asserts task fields and `status='pending'`. Cleanup calls `delete_enrich_run`.
- [ ] Run the test before implementation and confirm it fails because the helper/columns do not exist.
- [ ] Add the columns and indexes to `_DDL` and implement the three service helpers.
- [ ] Run focused integration test and confirm PASS.
- [ ] Commit: `feat(regulation): persist enrichment worker task state`.

### Task 2: Add durable regulation enrichment worker

**Files:**
- Create: `backend/package/pisuan/extensions/regulation_library/enrichment_worker.py`
- Modify: `backend/package/pisuan/extensions/regulation_library/enrichment_service.py`
- Modify: `backend/package/pisuan/services/task_registry.py`
- Test: `backend/test/unit/extensions/test_regulation_enrich_worker.py`

**Interfaces:**
- Produces Task type: `regulation_enrich`
- Produces handlers:
  - `run_regulation_enrich(context) -> dict`
  - `fail_regulation_enrich(context, error: str) -> None`
- Consumes: `get_enrich_run_by_task_id(task_id)`
- Consumes: `enrich_regulation_file(kb_id, file_id, doc_code, doc_name, doc_type)`
- Consumes: `finish_enrich_run(run_id, status, error_message=None, result=None)`

- [ ] Add unit tests for success, missing run, wrong initial status, worker exception, and cancellation. Use a fake TaskContext with `payload`, `set_progress`, `set_result`, and `raise_if_cancelled`; monkeypatch the service functions.
- [ ] Confirm tests fail because the worker module does not exist.
- [ ] Create `enrichment_worker.py` and register TaskDefinition `regulation_enrich`.
- [ ] Worker rules:
  - Load run by `context.payload['run_id']`.
  - Reject missing run or non-`pending` run.
  - Use run fields to call enrichment.
  - Check cancellation before and after enrichment.
  - Finish `success` and store result.
  - Failure hook finishes `failed` with the worker error.
- [ ] Run focused worker tests and registry tests.
- [ ] Commit: `feat(regulation): add durable enrichment worker`.

### Task 3: Add batch enqueue, list, and cancel APIs

**Files:**
- Modify: `backend/package/pisuan/extensions/regulation_library/router.py`
- Modify: `backend/package/pisuan/extensions/regulation_library/enrichment_service.py`
- Test: `backend/test/integration/api/test_regulation_batch_api.py`

**Interfaces:**
- Produces:
  - `POST /api/regulation-library/jobs`
  - `GET /api/regulation-library/jobs`
  - `POST /api/regulation-library/jobs/{task_id}/cancel`
- Request:
  - `{ "file_ids": ["file_a"], "options": { "skip_expert_conflict": true, "continue_on_table_error": true } }`
- Response:
  - `{ "job_id": "job_xxx", "tasks": [{ "task_id": "...", "run_id": "...", "file_id": "..." }] }`

- [ ] Add integration tests for:
  - unauthenticated request returns 401;
  - empty `file_ids` returns 400;
  - file outside bound KB returns 400;
  - missing `doc_code` returns 400;
  - valid request creates one pending run and one durable task per file;
  - GET `/jobs` returns task and run state.
- [ ] Implement endpoints. For each valid file: validate it belongs to the bound KB, call `start_enrich_run`, enqueue `regulation_enrich`, and attach `task_id` to the run.
- [ ] Implement `GET /jobs` by querying runs joined to task IDs, ordered by `started_at DESC`.
- [ ] Implement cancellation through existing `tasker.cancel_task`; worker failure hook converges the run.
- [ ] Run focused API tests.
- [ ] Commit: `feat(regulation): add governed batch enrichment jobs`.

### Task 4: Add page batch controls and live run visibility

**Files:**
- Modify: `web/src/views/RegulationLibraryView.vue`
- Modify: `web/src/extensions/regulation-library/regulation_api.js`
- Test: `web/test/unit/regulationLibraryBatch.test.js`

**Interfaces:**
- Consumes:
  - `regulationApi.createEnrichJobs(payload)`
  - `regulationApi.listEnrichJobs(params)`
  - `regulationApi.cancelEnrichJob(taskId)`

- [ ] Add API wrappers for create/list/cancel.
- [ ] Add unit tests with the existing frontend API mocking pattern. Assert:
  - selected file IDs are submitted without mutation or reorder;
  - default options are `{ skip_expert_conflict: true, continue_on_table_error: true }`;
  - cancel calls the encoded task ID.
- [ ] Add table row selection (`selectedFileIds`) and batch toolbar button.
- [ ] Add confirmation modal with default `doc_code`, `doc_name`, and `doc_type`.
- [ ] Submit `POST /jobs`, clear selection, refresh list, and poll once after two seconds.
- [ ] Show batch progress using run status counts.
- [ ] Run frontend tests, ESLint, and build.
- [ ] Commit: `feat(regulation): add governed batch processing controls`.

### Task 5: Real browser verification

**Files:**
- Create: `docs/vibe/2026-11-20-regulation-library-processing-browser-verification.md`

**Interfaces:**
- Consumes: bound KB `kb_yn2req38m2`
- Consumes: existing file `file_e3b028` / GB 18599-2020

- [ ] Use Playwright + local Chrome and storage token to open `/domain-factory/general/regulation-library`.
- [ ] Select GB 18599-2020 and submit a one-file batch job.
- [ ] Assert `POST /api/regulation-library/jobs` returns 200.
- [ ] Poll `GET /jobs` until task status is terminal.
- [ ] Assert the list row finally shows `success`, with `last_run_finished_at`.
- [ ] Open detail and assert `.detail-table tbody tr` is non-empty.
- [ ] Capture screenshots and console error count.
- [ ] Write browser evidence file with URL, timestamp, HTTP codes, screenshots, and unrelated environment errors.
- [ ] Commit browser evidence only.

### Task 6: Final regression and handoff

**Files:**
- No source changes unless regression exposes a defect.

**Interfaces:**
- Consumes all prior deliverables.

- [ ] Run focused backend regression:

```bash
docker compose exec api python -m pytest test/unit/extensions/test_regulation_documents.py test/unit/extensions/test_regulation_enrich_routing.py test/unit/extensions/test_regulation_enrich_worker.py -q
```

- [ ] Run integration regression:

```bash
docker compose exec api python -m pytest backend/test/integration/storage/test_regulation_enrich_run_task_fields.py backend/test/integration/api/test_regulation_batch_api.py -q
```

- [ ] Run frontend regression:

```bash
docker compose exec web pnpm test:unit
docker compose exec web pnpm exec eslint src/views/RegulationLibraryView.vue src/extensions/regulation-library/regulation_api.js --max-warnings=0
docker compose exec web pnpm run build
```

- [ ] Run whitespace check:

```bash
git diff --check -- backend web docs/superpowers
```

- [ ] Summarize changed files, API status codes, test counts, browser evidence, and remaining risks.
- [ ] Request real EIA engineer/expert acceptance before considering the redesign complete.
