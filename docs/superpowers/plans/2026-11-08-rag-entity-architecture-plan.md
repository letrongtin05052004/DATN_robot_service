# Unified Entity & Relation Resolver + RAG/FTS5 Fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Eliminate RAG entity misrouting, FTS5 `đ/Đ` blindness, and `CNC2` navigation/RAG failures by introducing a deterministic `Unified Entity & Relation Resolver` (`< 1 ms`), relational SQLite JOINs (`phong_ban` ⇄ `bo_mon` ⇄ `nhan_su`), `đ->d` FTS5 folding, and ground-truth synchronization with `iuh_x03_waypoints.yaml`.

**Architecture:** A centralized `QueryNormalizer` and `EntityResolver` (`src/entity_resolver.py`) normalizes Vietnamese accents (`đ->d`), splits alphanumeric boundaries (`CNC2 -> cnc 2`), extracts query intent slots (`ask_who | ask_where | ask_func | ask_contact | guide | free_qa`), and resolves rooms/departments/staff strictly on `code > canonical_name > aliases` (never free-text descriptions) with relational near-entity fallback (`head_office > lab`). `Relational FactAssembler` joins `phong_ban`, `bo_mon`, and `nhan_su` to answer the exact slot asked, while `knowledge_fts` indexes `đ->d` folded text and `NavigationIntentRouter` blocks unresolved guide commands from leaking into `QA_CHAT`.

**Tech Stack:** Python 3.12, SQLite3 (FTS5), PyYAML, Pytest.

**Spec:** `docs/superpowers/specs/2026-11-08-rag-entity-architecture-design.md`

## Global Constraints

- Ground truth alignment with `robot_service/ROS2/src/adam_bringup/config/iuh_x03_waypoints.yaml`: `X03.06` is the sole office of Bộ môn Cơ điện tử (`Phòng Trưởng bộ môn Cơ điện tử`, headed by `TS. Lê Ngọc Trân`); `X03.10` is strictly `PTN. Đo Lường` (no `"bo mon co dien tu"` alias).
- Entity matching MUST strictly use `code > canonical_name > aliases`; free-text descriptions (`chuc_nang`, `ghi_chu`) MUST NEVER be used to score entity identity.
- All existing navigation and conversation safety contracts (`test_navigation_room_and_intent.py`, `test_navigation_queue_and_coordinator.py`, `test_round2_session_memory.py`, `test_source_grounding.py`, `test_task_d_retrieval.py`) MUST pass with 0 regressions.

## Review Focus

- Near-entity queries where the exact room name does not exist in SQLite (e.g., *"ai phụ trách phòng bộ môn cơ điện tử?"* -> must resolve `NEAR` to `X03.06 - Phòng Trưởng bộ môn Cơ điện tử` + `TS. Lê Ngọc Trân`, never `X03.07` or `X03.10`).
- Alphanumeric-glued room names in both navigation and Q&A (`"phòng CNC2"`, `"phòng thực hành CNC2"`, `"PTN in 3D"` -> must resolve `EXACT` to `X03.11` / `X03.12`).
- Pronoun/question-word collisions with room names (`"ai"` vs `"AI"` in `X03.07`; `"mình"` vs `"Thông Minh"` in `X03.07`/`X03.03`; `"cơ"` in `"cơ điện tử"` must not be stripped as a stopword).
- Unresolved navigation commands with explicit guide verbs (*"Bạn hãy dẫn mình đến phòng XYZ đi"* -> must return `IntentKind.CLARIFY_ROOM`, never leak to `QA_CHAT`).
- Vietnamese words with `đ/Đ` (`"điện"`, `"đo"`, `"động"`, `"Đặng Hoàng Minh"`) queried via FTS5 (`knowledge_fts`) with or without diacritics.

---

### Task 1: Ground-Truth Data Sync (`X03.06` vs `X03.10`) & FTS5 `đ/Đ` Indexing Fix

**Files:**
- Modify: `robot_service/AI ADAM/src/init_database.py:160-215`
- Modify: `robot_service/AI ADAM/src/database_schema.py:450-533`
- Modify: `robot_service/AI ADAM/data/khoa_co_khi.db`
- Test: `robot_service/AI ADAM/tests/test_rag_entity_and_fts_fixes.py`

**Interfaces:**
- Produces: `fold_fts_index_text(text: str) -> str` in `src/database_schema.py`
- Produces: Synchronized `phong_ban` rows (`X03.06` with `bo_mon_co_dien_tu` aliases, `X03.10` strictly `PTN. Đo Lường`) and `knowledge_fts` populated with `đ->d` & letter-digit split searchable tokens.

- [ ] **Step 1: Write failing tests for `X03.06`/`X03.10` ground-truth sync and FTS5 `đ/Đ` search**
- [ ] **Step 2: Run pytest on `test_rag_entity_and_fts_fixes.py` to verify RED failure**
- [ ] **Step 3: Implement `fold_fts_index_text` in `database_schema.py`, update `init_database.py`, and apply migration/refresh to `khoa_co_khi.db`**
- [ ] **Step 4: Run pytest to verify GREEN**

---

### Task 2: Unified `QueryNormalizer`, `EntityResolver` & `Relational FactAssembler`

**Files:**
- Create: `robot_service/AI ADAM/src/entity_resolver.py`
- Modify: `robot_service/AI ADAM/src/db_tools.py`
- Modify: `robot_service/AI ADAM/src/conversation/entity_memory.py`
- Test: `robot_service/AI ADAM/tests/test_rag_entity_and_fts_fixes.py`

**Interfaces:**
- Produces:
  - `QueryNormalizer.normalize(query: str) -> NormalizedQuery` (fields: `raw`, `folded`, `tokens`, `content_tokens`, `slot`, `room_category_hint`, `room_codes`)
  - `EntityResolver.resolve_room(query: str) -> EntityResolutionResult` (`status: Literal["EXACT", "NEAR", "AMBIGUOUS", "NONE"]`, `primary: dict | None`, `candidates: list[dict]`, `near_reason: str`)
  - `FactAssembler.format_room_answer(resolution: EntityResolutionResult, normalized: NormalizedQuery) -> str`
- Consumes: `khoa_co_khi.db` tables (`phong_ban`, `bo_mon`, `nhan_su`)

- [ ] **Step 1: Write failing unit & integration tests for `QueryNormalizer`, `EntityResolver` (`EXACT` & `NEAR` relational resolution), `FactAssembler` (`ask_who`, `ask_where`, `ask_func`), and `fast_search_khoa` / `tra_cuu_phong_ban`**
- [ ] **Step 2: Run pytest to verify RED failure**
- [ ] **Step 3: Implement `src/entity_resolver.py` and wire `db_tools.py` (`tra_cuu_phong_ban`, `_structured_direct_answer`, `route_structured_tool_query`, `fast_search_khoa`) & `entity_memory.py`**
- [ ] **Step 4: Run pytest to verify GREEN**

---

### Task 3: `HybridRetriever` Reranking, Query Expansion & Intent Classification Fixes

**Files:**
- Modify: `robot_service/AI ADAM/src/retrieval.py`
- Test: `robot_service/AI ADAM/tests/test_rag_entity_and_fts_fixes.py`
- Test: `robot_service/AI ADAM/tests/test_task_d_retrieval.py`

**Interfaces:**
- Consumes: `QueryNormalizer`, `EntityResolver` from `src/entity_resolver.py`
- Produces: Updated `classify_query_intent`, `requires_verified_internal_source`, `expand_natural_query`, `HybridRetriever._query_terms`, `HybridRetriever._allowed_entity_types_for_intent`, and `HybridRetriever._rerank` in `src/retrieval.py`.

- [ ] **Step 1: Write failing tests for `classify_query_intent("ai phụ trách...")`, `expand_natural_query("dẫn mình đến phòng thực hành CNC2")`, `_query_terms("phòng thực hành CNC2")`, and `HybridRetriever.retrieve` ranking**
- [ ] **Step 2: Run pytest to verify RED failure**
- [ ] **Step 3: Update `src/retrieval.py` to preserve `"cơ"` and digits, remove `"địa điểm phòng nộp"` expansion pollution on non-submission queries, allow `{"nhan_su", "phong_ban", "bo_mon"}` on `"ai phụ trách..."`, and boost resolved entities in `_rerank`**
- [ ] **Step 4: Run pytest to verify GREEN**

---

### Task 4: Navigation `RoomRegistry` Letter-Digit Splitting & `NavigationIntentRouter` Guard

**Files:**
- Modify: `robot_service/AI ADAM/src/navigation/room_registry.py`
- Modify: `robot_service/AI ADAM/src/navigation/intent_router.py`
- Test: `robot_service/AI ADAM/tests/test_navigation_room_and_intent.py`
- Test: `robot_service/AI ADAM/tests/test_navigation_queue_and_coordinator.py`

**Interfaces:**
- Modifies: `fold_tokens(text: str) -> str` in `src/navigation/room_registry.py` (splits `CNC2 -> cnc 2`, normalizes spoken numbers `"cnc hai" -> "cnc 2"`, syncs default aliases for `X03.06` vs `X03.10`, and avoids matching pronoun `"mình"` against `"thông minh"`).
- Modifies: `NavigationIntentRouter.route()` in `src/navigation/intent_router.py` (returns `IntentKind.CLARIFY_ROOM` when `has_guide_verb` is `True` and `room_match.status == "NONE"`, instead of leaking to `QA_CHAT`).

- [ ] **Step 1: Write failing tests in `test_navigation_room_and_intent.py` for `"Bạn hãy dẫn mình đến phòng CNC2 đi"`, `"Bạn hãy dẫn mình đến phòng thực hành CNC2 đi"`, `"Dẫn mình đến phòng bộ môn cơ điện tử"`, and unknown room with guide verb (`"Bạn hãy dẫn mình đến phòng XYZ đi"` -> `CLARIFY_ROOM`)**
- [ ] **Step 2: Run pytest on `test_navigation_room_and_intent.py` to verify RED failure**
- [ ] **Step 3: Implement fixes in `room_registry.py` and `intent_router.py`**
- [ ] **Step 4: Run full navigation & RAG test suites to verify GREEN**
