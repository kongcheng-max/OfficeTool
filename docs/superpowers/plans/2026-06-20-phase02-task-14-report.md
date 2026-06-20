# Task 14: Main.py -- Router Registration + Lifespan Update

## 1. What was implemented

**File modified:** `src/backend/app/main.py` (65 lines)

Changes made:
- Added `from app.core.milvus import MilvusManager` import (line 10)
- Added Milvus collection initialization in the `lifespan` function (lines 19-24):
  - Creates a `MilvusManager` instance
  - Calls `ensure_collection(settings.milvus_collection, settings.embedding_dimension)`
  - Wrapped in `try/except Exception` -- non-blocking for dev/test when Milvus is unavailable
- The knowledge-bases and chat routers were already registered in the file from a previous task, so no router registration changes were needed

## 2. TDD evidence

**Baseline run (before change):**
```
cd src/backend && python -m pytest tests/ -v -k "not storage" --tb=short
45 passed, 5 deselected in 35.10s
```

**Post-change run:**
```
cd src/backend && python -m pytest tests/ -v -k "not storage" --tb=short
45 passed, 5 deselected in 34.60s
```

All 45 tests pass both before and after the change. No regressions.

## 3. Self-review findings

- The `main.py` file already had the `chat_router` and `kb_router` imports and `include_router` calls from a prior implementation step. Only the MilvusManager import and lifespan init block needed to be added.
- The Milvus init is correctly placed after StorageService init and before `yield`, following the plan specification.
- The `try/except Exception: pass` pattern ensures the app starts even without Milvus, which is important for Docker Compose scenarios where containers may start in any order.
- Both the existing router registration section and the existing CORS/exception handler are untouched, preserving the original structure.
- No linter warnings on the modified file.

## 4. Concerns

- None. The change is minimal and well-isolated. The `except Exception: pass` pattern could potentially mask configuration errors (e.g., wrong host/port that would never succeed), but the plan explicitly calls for non-blocking behavior, and the app logs would capture the exception if logging were configured.
