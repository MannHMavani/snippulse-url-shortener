---
trigger: always_on
---

# 🏛️ Ax-Stitch Architecture & Code Structure Guidelines

**Description:**
Mandatory architectural guidelines, design patterns, and project structure rules derived from the **Ax-Stitch** backend. All code developed in this project must strictly mirror and preserve the structure, layer isolation, and conventions established in `ax-stitch`.

---

## 📁 1. Project Directory Structure

All application source code resides under `src/`. The architecture enforces a strict layered Domain-Driven Design (DDD):

```text
src/
├── core/                        # Shared infrastructure, single source of truth
│   ├── config.py                # Centralized Pydantic Settings singleton (settings)
│   ├── database.py              # Engine, connection pooling, get_db & get_async_db
│   ├── logging_config.py        # Structured logging (Log.info, Log.error)
│   ├── response.py              # Standardized API response wrappers (APIResponse, etc.)
│   ├── routes.py                # Master router aggregator & version mounting
│   ├── models/                  # ALL SQLAlchemy ORM models (strictly centralized)
│   │   ├── __init__.py          # Exports all models to avoid circular imports
│   │   └── <entity>.py          # Type-annotated Mapped declarative models
│   ├── schemas/                 # Common/shared Pydantic schemas (base, auth_context)
│   ├── dependencies/            # Reusable FastAPI dependencies (auth, organization)
│   ├── middlewares/             # Custom middlewares (correlation_id, request_timeout)
│   ├── exceptions/              # Custom HTTP exception hierarchy & global handlers
│   ├── constants/               # Global constants, error codes, and message catalogs
│   │   └── messages/            # success/, validation_errors/, server_errors/
│   └── helpers/                 # Shared utilities (jwt, gcloud, cloud_tasks, etc.)
│
├── apps/                        # Domain-Driven Feature Modules
│   ├── <domain>/                # E.g., organization, recipients, chat, manual_content, hub/
│   │   ├── routes.py            # FastAPI endpoints, route parameters, dependency injection
│   │   ├── services.py          # Core business logic, async DB queries, transaction handling
│   │   ├── schemas.py           # Domain Pydantic V2 payload and response models
│   │   ├── helpers.py           # Domain-specific helpers, tree builders, normalizers
│   │   └── queries/             # (Optional) Raw .sql files for complex reporting queries
│
├── auth/                        # Authentication & authorization module
│   ├── routes.py, services.py, schemas.py, dependencies.py, helpers.py
│
├── integrations/                # External services & third-party connectors
│   ├── <provider>/              # E.g., langfuse, xtremepush, prefect
│
├── alembic/                     # Database migrations
│   ├── development/             # Development migration versions
│   └── production/              # Production migration versions
│
├── seeds/                       # Database seed runners and datasets
│   ├── runner.py, seed_order.yaml, data/
│
├── tests/                       # Pytest test suite (test_<feature>.py)
└── main.py                      # FastAPI application entrypoint with lifespan events
```

---

## 📐 2. Core Architectural Invariants

### A. Centralized Models (`src/core/models/`)
* **Never create ORM models in domain app directories.** All SQLAlchemy ORM models must live in `src/core/models/`.
* **Export in `__init__.py`:** Every model must be imported and re-exported in `src/core/models/__init__.py` to eliminate circular dependencies and ensure discovery by Alembic.
* **SQLAlchemy 2.0 Declarative Mapping:** Always use modern type annotations:
  ```python
  from sqlalchemy import BigInteger, String, Boolean, DateTime
  from sqlalchemy.orm import Mapped, mapped_column, relationship
  from core.database import Base
  from core.helpers.base import utc_now

  class MyEntity(Base):
      __versioned__ = {}
      __tablename__ = "my_entity"
      __table_args__ = {"extend_existing": True}

      id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
      name: Mapped[str] = mapped_column(String, nullable=False)
      deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
      created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), default=utc_now)
      updated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
  ```

### B. Database Access & Dependency Injection
* **Async-First Execution:** Default to asynchronous database sessions using `AsyncSession`:
  ```python
  from sqlalchemy.ext.asyncio import AsyncSession
  from core.database import get_async_db

  @router.get("/items", include_in_schema=settings.ALLOW_OPENAPI)
  async def get_items(db: AsyncSession = Depends(get_async_db)):
      ...
  ```
* **No Manual Engine Instantiation:** Never instantiate `create_engine` or `sessionmaker` inside routes or services. Always inject via `Depends(get_async_db)` or `Depends(get_db)`.
* **SQLAlchemy 2.0 2.0 Select Syntax:** Never use legacy 1.x query syntax (`db.query(...)`). Always use `select(...)`:
  ```python
  from sqlalchemy import select

  stmt = select(MyEntity).where(MyEntity.deleted.is_not(True))
  result = await db.execute(stmt)
  items = result.scalars().all()
  ```

### C. Domain App File Separation
Each domain module inside `src/apps/<domain>/` must adhere to strict single-responsibility file boundaries:
1. **`routes.py`**:
   - Handles HTTP routing, path/query parameter parsing, and dependency injection (`db`, `current_user`).
   - Tags every router: `router = APIRouter(tags=["<Domain>"])`.
   - Passes OpenAPI flags: `include_in_schema=settings.ALLOW_OPENAPI`.
   - Never contains database queries or business logic; immediately delegates to `services.py`.
2. **`services.py`**:
   - Houses pure business logic, database queries, and external API orchestration.
   - Formats return payloads using Pydantic V2: `MyModel.model_validate(data).model_dump(mode=STRING_JSON)`.
   - Wraps and returns standardized responses using `APIResponse(...)`.
3. **`schemas.py`**:
   - Pydantic models for payload validation and response serialization.
   - Uses Pydantic V2 config (`from_attributes = True`).
4. **`helpers.py`**:
   - Stateless helper functions, tree construction, ID validators, and normalizers.
5. **`queries/` (Optional)**:
   - For complex reporting queries, store raw `.sql` files in this subfolder instead of embedding giant multi-line SQL strings in Python code.

### D. Settings, Configuration & Environment
* **Singleton Access Only:** Always import settings from `core.config`:
  ```python
  from core.config import settings
  ```
* **Zero `os.getenv` in Apps:** Never call `os.getenv()` or `os.environ` in domain routes, services, or models. All environment variables must be declared in the Pydantic Settings class in `core/config.py`.

### E. Standardized API Responses
* **Consistent Envelope:** All endpoints must return standard responses via `core.response`:
  ```python
  from core.response import APIResponse, APIBadRequest, APIInternalServerError, APINotFound
  ```
* **Centralized Messages:** Hardcoding user-facing strings or response messages in service logic is strictly forbidden. Import messages from:
  - `core.constants.messages.success.<domain>`
  - `core.constants.messages.validation_errors.<domain>`
  - `core.constants.messages.server_errors.<domain>`
* **Usage Pattern:**
  ```python
  return APIResponse(
      message=MESSAGE_SUCCESS_ITEM_FETCHED,
      data=ItemModel.model_validate(item).model_dump(mode=STRING_JSON),
  )
  ```

### F. Structured Logging
* Always use the centralized structured logger:
  ```python
  from core.logging_config import Log

  Log.info("Action performed successfully", extra={"user_id": user_id})
  Log.error("Operation failed", exc_info=True)
  ```
* Never use standard `print()` statements.

### G. Router Aggregation & Endpoint Versioning
All routers must be registered in `src/core/routes.py` under the appropriate router group:
* `router_v1` (`/api/{API_VERSION}`) – Standard public/Hub REST endpoints.
* `router_v2` (`/api/v2`) & `router_v3` (`/api/v3`) – Successive API iterations.
* `service_router_v1` (`/{API_VERSION}`) – Service-to-service, internal webhooks, and task queue triggers.

---

## 🛠️ 3. Step-by-Step Implementation Protocol

When implementing any new feature or endpoint, follow this exact sequence:
1. **Model Definition:** Define the entity in `src/core/models/<model>.py`.
2. **Model Registration:** Import and export the model in `src/core/models/__init__.py`.
3. **Migrations:** Generate migrations under `alembic/development/` (and mirror to `alembic/production/`).
4. **Constants & Messages:** Add required message constants in `src/core/constants/messages/...`.
5. **Schemas:** Create input payload and response models in `src/apps/<domain>/schemas.py`.
6. **Services & Helpers:** Write business logic and async queries in `src/apps/<domain>/services.py` (with utilities in `helpers.py`).
7. **Routes:** Wire up FastAPI endpoints in `src/apps/<domain>/routes.py`.
8. **Master Registration:** Mount the router in `src/core/routes.py`.
9. **Automated Testing:** Create corresponding test cases in `src/tests/test_<feature>.py`.

