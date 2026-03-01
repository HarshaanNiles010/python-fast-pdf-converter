# TODO — Python Fast PDF Converter

## Package Manager

This project uses **[uv](https://docs.astral.sh/uv/)** — a fast Python package manager and project tool. Do **not** use `pip` or `poetry`.

### Common Commands

```bash
uv sync                           # Install all dependencies from lock file
uv add <package>                  # Add a new dependency
uv add --dev <package>            # Add a dev dependency
uv run python main.py             # Run a script
uv run uvicorn main:app --reload  # Run the FastAPI server
uv run pytest                     # Run tests
uv run alembic upgrade head       # Run migrations
uv run celery -A worker.celery_app worker --loglevel=info  # Start Celery worker
```

> **Note:** A `requirements.txt` is provided for compatibility (Docker, CI, pip users). The source of truth is `pyproject.toml` + `uv.lock`.

---

## Phase 1 — Project Skeleton & Infrastructure

- [ ] Update `pyproject.toml` with all required dependencies (`uv add ...`)
- [ ] Create `.env.example` with all environment variables
- [ ] Create `.env` (local, gitignored) from `.env.example`
- [ ] Update `config.py` — switch to `pydantic-settings` (`BaseSettings`) loading from `.env`
- [ ] Create `Dockerfile` with LibreOffice, Pandoc, texlive, uv
- [ ] Create `docker-compose.yml` (api, worker, db, redis)
- [ ] Verify all four containers start and can connect to each other
- [ ] Set up structured logging in `config.py:setup_logging()`

## Phase 2 — Database & Auth

- [ ] Create `db/` package: `session.py` (engine, sessionmaker, `get_db` dependency)
- [ ] Create `db/models.py` — `User` model (UUID PK, email, hashed_password, is_active, timestamps)
- [ ] Create `db/models.py` — `ConversionTask` model (UUID PK, user FK, S3 keys, status enum, timestamps)
- [ ] Install and configure Alembic (`uv add alembic`)
- [ ] Generate initial migration (`uv run alembic revision --autogenerate -m "initial"`)
- [ ] Run migration (`uv run alembic upgrade head`)
- [ ] Create `auth/` package: `schemas.py` (RegisterRequest, LoginRequest, TokenResponse)
- [ ] Create `auth/service.py` — `create_user()`, `authenticate()`, `generate_tokens()`
- [ ] Create `auth/dependencies.py` — `get_current_user` (JWT decode + DB lookup)
- [ ] Create `auth/router.py` — `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`
- [ ] Register auth router in `main.py`
- [ ] Write tests: `tests/test_auth.py`

## Phase 3 — S3 Storage Layer

- [ ] Create `storage/` package
- [ ] Implement `storage/s3.py` — `S3Client` class:
  - [ ] `generate_presigned_upload(key, content_type, expiry)` → URL
  - [ ] `generate_presigned_download(key, expiry)` → URL
  - [ ] `delete_object(key)`
- [ ] Add `POST /convert/presign-upload` endpoint in conversion router
- [ ] Write tests: `tests/test_storage.py` (mocked S3 via `moto` or `unittest.mock`)

## Phase 4 — Conversion Engine

- [ ] Create `conversion/converters/` package
- [ ] Implement `base.py` — `BaseConverter` ABC (`supported_mime_types()`, `convert()`)
- [ ] Implement `libreoffice.py` — `LibreOfficeConverter`
  - [ ] Subprocess call to `libreoffice --headless --convert-to pdf`
  - [ ] Support: .docx, .doc, .xlsx, .xls, .pptx, .ppt, .odt, .ods, .odp, .rtf, .csv, .tsv
- [ ] Implement `pillow.py` — `PillowConverter`
  - [ ] Image → PDF via Pillow
  - [ ] Support: .png, .jpg, .jpeg, .gif, .bmp, .tiff, .webp
  - [ ] Handle multi-frame images (GIF, TIFF) → multi-page PDF
- [ ] Implement `pandoc.py` — `PandocConverter`
  - [ ] Subprocess call to `pandoc -o output.pdf`
  - [ ] Support: .md, .html, .txt, .rst, .epub, .latex, .tex
- [ ] Implement converter registry in `converters/__init__.py` — `get_converter(mime_type)`
- [ ] Write tests: `tests/test_converters.py` with sample files

## Phase 5 — Celery Integration

- [ ] Create `worker/` package
- [ ] Implement `worker/celery_app.py` — Celery app config (Redis broker, acks_late, time limits)
- [ ] Implement `worker/tasks.py` — `convert_file(task_id)` task:
  - [ ] Download source from S3
  - [ ] Detect MIME type (python-magic)
  - [ ] Select converter via registry
  - [ ] Convert to PDF
  - [ ] Upload PDF to S3
  - [ ] Update DB status (COMPLETED / FAILED)
  - [ ] Publish event to Redis pub/sub
  - [ ] Clean up temp files in `finally` block
- [ ] Create `conversion/router.py`:
  - [ ] `POST /convert` — create task row, dispatch Celery task, return 202
  - [ ] `GET /convert/{task_id}` — return task status
  - [ ] `GET /convert/{task_id}/download` — return presigned download URL
  - [ ] `GET /convert/history` — paginated list of user's tasks
- [ ] Create `conversion/schemas.py` — request/response models
- [ ] Create `conversion/service.py` — business logic
- [ ] Register conversion router in `main.py`
- [ ] Write tests: `tests/test_conversion.py`

## Phase 6 — Real-Time Notifications

- [ ] Create `notifications/` package
- [ ] Implement `notifications/manager.py` — `ConnectionManager` (per-user WebSocket tracking)
- [ ] Implement `notifications/pubsub.py` — Redis pub/sub listener + publisher
- [ ] Implement `notifications/router.py` — `WebSocket /ws/notifications?token=<jwt>`
  - [ ] Validate JWT from query param
  - [ ] Subscribe to Redis channel `notifications:{user_id}`
  - [ ] Forward messages to WebSocket
- [ ] Wire Celery task completion → Redis publish in `worker/tasks.py`
- [ ] Register WebSocket router in `main.py`
- [ ] Write tests: `tests/test_notifications.py`

## Phase 7 — Hardening & Polish

- [ ] Add rate limiting (`slowapi`)
- [ ] Add file size validation (reject uploads > `MAX_UPLOAD_SIZE_MB`)
- [ ] Add CORS middleware (`ALLOWED_ORIGINS` from config)
- [ ] Add `GET /health` endpoint (check DB + Redis connectivity)
- [ ] Add filename sanitization (strip path traversal, limit length)
- [ ] Add orphaned S3 object cleanup (Celery beat periodic task)
- [ ] Set up structured JSON logging for production
- [ ] Write end-to-end tests
- [ ] Verify OpenAPI/Swagger docs auto-generated at `/docs`

---

## Stretch Goals (Post-MVP)

- [ ] Batch conversion (upload multiple files, one task per file)
- [ ] Conversion progress percentage (for large files)
- [ ] User dashboard / usage stats
- [ ] Admin endpoints (list all users, view all tasks)
- [ ] Flower integration for Celery monitoring
- [ ] S3 lifecycle policy for auto-deleting old PDFs
- [ ] Rate limiting per user tier (free vs paid)
