# Standard Limit Governance Unification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Establish a domain-neutral, read-only governance bridge that makes EIA reference standards and general-domain DB limit rows observable in one contract and UI.

**Architecture:** Phase 0 uses a transitional logical bridge instead of physical migration. `references/standards_index.json` remains the EIA registry/reference projection owner; PostgreSQL `standard_indicators` remains the operational indicator row owner. A new governance service joins both by normalized `doc_code`, derives a domain-neutral `layer`/`domain` contract, exposes it through the regulation-library API, and renders it in a new general-domain read-only page. No writes, migration, or writer contract change occur in Phase 0.

**Tech Stack:** FastAPI, SQLAlchemy/asyncpg/PostgreSQL, Python stdlib JSON, Vue 3, Ant Design Vue conventions, happy-dom/Vitest-style Node tests, Playwright Chrome.

**Spec:** `docs/superpowers/specs/2026-11-21-unified-standard-limit-governance-design.md`

## Global Constraints

- Phase 0 is read-only; no endpoint or UI action may mutate `standards_index.json`, `standard_indicators`, graph data, or writer skill state.
- Registry rows remain owned by `references/standards_index.json`; indicator rows remain owned by PostgreSQL `standard_indicators`.
- Governance output must preserve provenance: registry vs DB, `source`, `layer`, `doc_code`, `unit_no`, and available source anchor.
- Domain values are `eia` for registry-linked standards and `general` for DB-only standards in Phase 0.
- Layer values are `authority` for `source=expert`, `reviewed` for verified enrich rows, and `candidate` for unverified enrich rows.
- The page lives under General Domain at `/domain-factory/general/standard-governance` and is admin-gated.
- Do not change `lookup_standard_indicator`, the writer SKILL, `data/`, or the worker enrichment contract in Phase 0.

---

### Task 1: Governance contract service

**Files:**

- Create: `backend/package/pisuan/services/standard_governance_service.py`
- Test: `backend/test/unit/services/test_standard_governance_service.py`

**Interfaces:**

- Consumes: `references/standards_index.json`; PostgreSQL `standard_indicators`.
- Produces: `await get_standard_governance_snapshot(domain, source, layer, keyword)` returning `{ generated_at, contracts, summary, standards }`.

- [x] Write failing unit tests for registry/DB joining, domain inference, layer derivation, filtering, and Decimal/Timestamp normalization.
- [x] Implement the service without changing either source store.
- [x] Run focused service tests until green.

### Task 2: Read-only governance API

**Files:**

- Modify: `backend/package/pisuan/extensions/regulation_library/router.py`
- Test: `backend/test/integration/api/test_standard_governance_api.py`

**Interfaces:**

- Consumes: `get_standard_governance_snapshot`.
- Produces: `GET /api/regulation-library/governance/standards`.

- [x] Write failing real-HTTP tests for admin success and inherited authentication.
- [x] Add admin read endpoint with explicit 404/500 error mapping.
- [x] Run focused API integration tests until green.

### Task 3: General governance UI

**Files:**

- Create: `web/src/apis/standard_governance.js`
- Create: `web/src/views/StandardGovernanceView.vue`
- Modify: `web/src/router/index.js`
- Modify: `web/src/components/factory-core/GeneralLayout.vue`
- Test: `web/test/unit/standardGovernanceApi.test.js`

**Interfaces:**

- Consumes: `GET /api/regulation-library/governance/standards`.
- Produces: route `/domain-factory/general/standard-governance`.

- [x] Add the API owner with filter encoding.
- [x] Add the general-domain read-only governance screen with summary, filters, registry/DB provenance, and expandable indicator rows.
- [x] Register route and admin navigation.
- [x] Add focused API contract tests.
- [x] Run targeted ESLint, focused frontend test, and production build.

### Task 4: Governance decision and browser evidence

**Files:**

- Create: `docs/develop-guides/decisions/implemented/2026-11-21-standard-limit-governance-transitional-bridge.md`
- Create/Update: browser evidence under `.tmp/standard-governance-browser-verification/`

**Interfaces:**

- Consumes: implemented service/API/UI.
- Produces: traceable architectural decision and real Chrome evidence.

- [x] Record the transitional-bridge decision, alternatives, consequences, and verification.
- [x] Run real Chrome verification for navigation, filters, registry/DB rows, dark mode, and console/page errors.
- [x] Run `git diff --check` and summarize passing/failing scope.

## Later Phases

### Phase 1 — Canonical registry and write governance

Introduce a DB-backed domain-neutral standard registry, source batch/provenance, import from `standards_index.json`, conflict handling, and write workflows. Keep file/reference export as an explicit projection.

### Phase 2 — Writer contract migration

Move standard-number legality, tier metadata, and effective-status checks to the canonical service/API. Keep offline writer compatibility through a versioned, explicitly published snapshot.

### Phase 3 — Cross-domain authoring consumption

Expose governed standards to general-domain authoring and compliance flows with domain/scene filters, while preserving EIA-specific semantics as metadata rather than table ownership.
