# Python Fast PDF Converter — Architecture & Implementation Plan

## 1. Project Overview

A FastAPI-based file-to-PDF conversion service supporting a wide range of input formats. Users register, upload files, and receive converted PDFs — all backed by async task processing, real-time notifications, and cloud storage.

### Tech Stack

| Layer | Technology |
|---|---|
| Web framework | FastAPI (async, Python 3.14) |
| Package manager | uv |
| Database | PostgreSQL (SQLAlchemy ORM + Alembic migrations) |
| Task queue | Celery (Redis broker) |
| Notifications | WebSocket (FastAPI) + Redis pub/sub |
| Storage | AWS S3 (presigned upload/download URLs) |
| Auth | JWT (register/login, access + refresh tokens) |
| Conversion | LibreOffice (docs/spreadsheets/slides), Pillow (images), Pandoc (markup/text) |
| Infrastructure | Docker Compose (FastAPI, PostgreSQL, Redis, Celery worker) |

---

## 2. Target File & Folder Structure

```
python-fast-pdf-converter/
├── main.py                        # FastAPI app factory, lifespan, middleware
├── config.py                      # Settings (pydantic-settings), logging setup
├── exception.py                   # Custom exception hierarchy
├── exception_handler.py           # FastAPI exception handler registration
│
├── auth/
│   ├── __init__.py
│   ├── router.py                  # POST /auth/register, POST /auth/login, POST /auth/refresh
│   ├── schemas.py                 # RegisterRequest, LoginRequest, TokenResponse
│   ├── service.py                 # create_user, authenticate, generate_tokens
│   └── dependencies.py            # get_current_user dependency (JWT decode)
│
├── conversion/
│   ├── __init__.py
│   ├── router.py                  # POST /convert, GET /convert/{id}, GET /convert/history
│   ├── schemas.py                 # ConversionRequest, ConversionResponse, StatusEnum
│   ├── service.py                 # initiate_conversion, get_status, get_history
│   └── converters/
│       ├── __init__.py            # Converter registry + get_converter()
│       ├── base.py                # BaseConverter ABC
│       ├── libreoffice.py         # LibreOfficeConverter (docs, spreadsheets, slides)
│       ├── pillow.py              # PillowConverter (images)
│       └── pandoc.py              # PandocConverter (markdown, HTML, text, etc.)
│
├── notifications/
│   ├── __init__.py
│   ├── router.py                  # WebSocket /ws/notifications
│   ├── manager.py                 # ConnectionManager (per-user WebSocket tracking)
│   └── pubsub.py                  # Redis pub/sub listener + publisher
│
├── storage/
│   ├── __init__.py
│   └── s3.py                      # S3Client: generate_presigned_upload, generate_presigned_download, delete_object
│
├── db/
│   ├── __init__.py
│   ├── session.py                 # async engine, sessionmaker, get_db dependency
│   └── models.py                  # User, ConversionTask ORM models
│
├── worker/
│   ├── __init__.py
│   ├── celery_app.py              # Celery app configuration
│   └── tasks.py                   # convert_file task
│
├── alembic/
│   ├── env.py
│   ├── versions/                  # Migration files
│   └── alembic.ini
│
├── tests/
│   ├── conftest.py                # Fixtures (test client, test DB, mock S3)
│   ├── test_auth.py
│   ├── test_conversion.py
│   ├── test_converters.py
│   ├── test_notifications.py
│   └── test_storage.py
│
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── uv.lock
├── .env.example
├── .python-version                # 3.14
└── CLAUDE.md
```

---

## 3. Data Flow

```
                                    ┌─────────────────────────────────────────────────┐
                                    │                   CLIENT                        │
                                    │                                                 │
                                    │  1. Register/Login ──► Get JWT                  │
                                    │  2. Request presigned upload URL                │
                                    │  3. Upload file directly to S3                  │
                                    │  4. POST /convert with S3 key                   │
                                    │  5. Connect WebSocket /ws/notifications         │
                                    │  6. Receive real-time status updates            │
                                    │  7. Download PDF via presigned download URL     │
                                    └──────┬──────────────────────────────┬───────────┘
                                           │                              │
                                    ───────▼──────────────────────────────▼────────
                                    │              FastAPI Server                 │
                                    │                                             │
                                    │  ┌─────────────┐    ┌───────────────────┐   │
                                    │  │ Auth Router │    │ Conversion Router │   │
                                    │  │ JWT verify  │    │ Validate request  │   │
                                    │  └─────────────┘    │ Create task (DB)  │   │
                                    │                     │ Dispatch to Celery│   │
                                    │                     └────────┬──────────┘   │
                                    │                              │              │
                                    │  ┌───────────────────────────┼───────────┐  │
                                    │  │ WebSocket Router          │           │  │
                                    │  │ Subscribe to Redis        │           │  │
                                    │  │ Push updates to client    │           │  │
                                    │  └───────────────────────────┼───────────┘  │
                                    ──────────────────────────────-┼───────────────
                                                                   │
                              ┌────────────────────────────────────▼──────────────────┐
                              │                    Celery Worker                      │
                              │                                                       │
                              │  1. Download source file from S3                      │
                              │  2. Select converter (registry pattern)               │
                              │  3. Convert to PDF (LibreOffice / Pillow / Pandoc)    │
                              │  4. Upload PDF to S3                                  │
                              │  5. Update task status in DB                          │
                              │  6. Publish completion event to Redis pub/sub         │
                              └───────────────────────────────────────────────────────┘

     ┌──────────┐         ┌──────────┐         ┌──────────┐
     │   S3     │         │ Postgres │         │  Redis   │
     │ (files)  │         │ (state)  │         │ (broker  │
     │          │         │          │         │ + pubsub)│
     └──────────┘         └──────────┘         └──────────┘
```

**Step-by-step:**

1. Client registers/logs in, receives JWT access + refresh tokens.
2. Client requests a presigned S3 upload URL from the API.
3. Client uploads the source file directly to S3 (bypasses server for large files).
4. Client calls `POST /convert` with the S3 object key and desired output format.
5. Server validates the request, creates a `ConversionTask` row (status=PENDING), dispatches a Celery task.
6. Celery worker picks up the task, downloads the file from S3, converts it, uploads the PDF back to S3.
7. Worker updates the DB row (status=COMPLETED, sets output S3 key) and publishes an event to Redis.
8. FastAPI's WebSocket handler (subscribed to Redis pub/sub) pushes the update to the connected client.
9. Client requests a presigned download URL and fetches the PDF directly from S3.

---

## 4. Database Models

### 4.1 User

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | UUID | PK, default uuid4 | |
| `email` | String(255) | UNIQUE, NOT NULL, indexed | Login identifier |
| `hashed_password` | String(255) | NOT NULL | bcrypt hash |
| `is_active` | Boolean | NOT NULL, default True | Soft disable |
| `created_at` | DateTime(tz) | NOT NULL, default utcnow | |
| `updated_at` | DateTime(tz) | NOT NULL, onupdate utcnow | |

### 4.2 ConversionTask

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | UUID | PK, default uuid4 | |
| `user_id` | UUID | FK → users.id, NOT NULL, indexed | Owner |
| `source_filename` | String(500) | NOT NULL | Original filename for display |
| `source_s3_key` | String(1000) | NOT NULL | S3 key of uploaded source |
| `source_mime_type` | String(255) | NOT NULL | Detected MIME type |
| `output_s3_key` | String(1000) | NULLABLE | S3 key of converted PDF (set on completion) |
| `output_file_size` | BigInteger | NULLABLE | PDF size in bytes |
| `status` | Enum(StatusEnum) | NOT NULL, default PENDING, indexed | See below |
| `error_message` | Text | NULLABLE | Populated on FAILED |
| `converter_used` | String(100) | NULLABLE | e.g. "libreoffice", "pillow" |
| `created_at` | DateTime(tz) | NOT NULL, default utcnow | |
| `updated_at` | DateTime(tz) | NOT NULL, onupdate utcnow | |
| `completed_at` | DateTime(tz) | NULLABLE | Set on COMPLETED/FAILED |

### 4.3 StatusEnum

```
PENDING → PROCESSING → COMPLETED
                     → FAILED
```

Values: `PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`

---

## 5. API Endpoints

### 5.1 Auth

| Method | Path | Auth | Request Body | Response | Description |
|---|---|---|---|---|---|
| POST | `/auth/register` | None | `{ email, password }` | `{ id, email }` (201) | Create account |
| POST | `/auth/login` | None | `{ email, password }` | `{ access_token, refresh_token, token_type }` | Issue tokens |
| POST | `/auth/refresh` | Bearer (refresh) | — | `{ access_token, token_type }` | Rotate access token |

### 5.2 Conversion

| Method | Path | Auth | Request Body / Params | Response | Description |
|---|---|---|---|---|---|
| POST | `/convert/presign-upload` | Bearer | `{ filename, content_type }` | `{ upload_url, s3_key }` | Presigned S3 upload URL |
| POST | `/convert` | Bearer | `{ s3_key, source_filename }` | `{ task_id, status }` (202) | Kick off conversion |
| GET | `/convert/{task_id}` | Bearer | — | `ConversionResponse` | Poll task status |
| GET | `/convert/{task_id}/download` | Bearer | — | `{ download_url }` | Presigned S3 download URL |
| GET | `/convert/history` | Bearer | `?page=1&size=20` | `Page[ConversionResponse]` | User's conversion history |

### 5.3 WebSocket

| Path | Auth | Description |
|---|---|---|
| `/ws/notifications?token=<jwt>` | JWT via query param | Real-time task status updates |

**WebSocket message format (server → client):**

```json
{
  "type": "task_update",
  "task_id": "uuid",
  "status": "COMPLETED",
  "download_url": "https://s3.../presigned",
  "error_message": null
}
```

---

## 6. Celery Task Design

### 6.1 Worker Configuration

```python
# worker/celery_app.py
celery_app = Celery("pdf_converter")
celery_app.conf.update(
    broker_url="redis://redis:6379/0",
    result_backend="redis://redis:6379/1",
    task_serializer="json",
    accept_content=["json"],
    task_acks_late=True,                # Re-deliver on worker crash
    worker_prefetch_multiplier=1,       # Fair scheduling for long tasks
    task_soft_time_limit=300,           # 5 min soft limit
    task_time_limit=360,                # 6 min hard kill
    task_track_started=True,
)
```

### 6.2 Task: `convert_file`

```
convert_file(task_id: str) -> None
```

**Steps:**

1. Load `ConversionTask` from DB; set status → PROCESSING.
2. Download source file from S3 to a temporary directory.
3. Detect MIME type (python-magic) and select converter via registry.
4. Call `converter.convert(input_path, output_path)`.
5. Upload output PDF to S3 (key: `outputs/{user_id}/{task_id}.pdf`).
6. Update DB: status → COMPLETED, set `output_s3_key`, `output_file_size`, `completed_at`.
7. Publish event to Redis channel `notifications:{user_id}`.
8. Clean up temp files in a `finally` block.

**On failure:**

- Catch exceptions, set status → FAILED, populate `error_message`.
- Publish failure event to Redis.
- Celery retry: up to 2 retries with exponential backoff for transient errors (S3 timeouts, DB connection errors). No retry for conversion errors (bad file format).

---

## 7. Converter Layer Architecture

### 7.1 BaseConverter (ABC)

```python
class BaseConverter(ABC):
    @abstractmethod
    def supported_mime_types(self) -> set[str]:
        """Return the set of MIME types this converter handles."""

    @abstractmethod
    def convert(self, input_path: Path, output_path: Path) -> None:
        """Convert input file to PDF at output_path. Raise on failure."""
```

### 7.2 Registry Pattern

```python
# conversion/converters/__init__.py
_REGISTRY: list[BaseConverter] = [
    LibreOfficeConverter(),
    PillowConverter(),
    PandocConverter(),
]

def get_converter(mime_type: str) -> BaseConverter:
    for converter in _REGISTRY:
        if mime_type in converter.supported_mime_types():
            return converter
    raise FileConversionError(f"Unsupported file type: {mime_type}")
```

**Priority order matters** — LibreOffice is checked first since it handles the most formats. If multiple converters support a type, the first match wins.

### 7.3 Converter Details

**LibreOfficeConverter** — subprocess call to `libreoffice --headless --convert-to pdf`
- Formats: `.docx`, `.doc`, `.xlsx`, `.xls`, `.pptx`, `.ppt`, `.odt`, `.ods`, `.odp`, `.rtf`, `.csv`, `.tsv`
- Needs LibreOffice installed in Docker image

**PillowConverter** — `Pillow` Image → PDF
- Formats: `.png`, `.jpg`, `.jpeg`, `.gif`, `.bmp`, `.tiff`, `.webp`
- Handles multi-frame images (GIF, TIFF) → multi-page PDF

**PandocConverter** — subprocess call to `pandoc -o output.pdf`
- Formats: `.md`, `.html`, `.txt`, `.rst`, `.epub`, `.latex`, `.tex`
- Needs Pandoc + a LaTeX engine (texlive) in Docker image

---

## 8. WebSocket + Redis Pub/Sub Notification Architecture

### 8.1 Connection Manager

```python
class ConnectionManager:
    def __init__(self):
        self._connections: dict[str, list[WebSocket]] = {}  # user_id → [websockets]

    async def connect(self, user_id: str, websocket: WebSocket): ...
    async def disconnect(self, user_id: str, websocket: WebSocket): ...
    async def send_to_user(self, user_id: str, message: dict): ...
```

### 8.2 Redis Pub/Sub Flow

```
Celery Worker                          FastAPI Server
     │                                      │
     │  PUBLISH notifications:{user_id}     │
     │  {"task_id": "...", "status": "..."} │
     │ ────────────────────────────────────►│
     │                                      │
     │                          Redis subscriber (background task)
     │                          listens on notifications:{user_id}
     │                                      │
     │                                      ▼
     │                          ConnectionManager.send_to_user()
     │                                      │
     │                                      ▼
     │                                  WebSocket push to client
```

**Implementation detail:** On WebSocket connect, the FastAPI server starts an asyncio task that subscribes to `notifications:{user_id}` on Redis. When a message arrives, it's forwarded to all of that user's active WebSocket connections. On disconnect, the subscription is cancelled.

### 8.3 Extracting JWT from WebSocket

WebSockets don't support Authorization headers from browsers. The JWT is passed as a query parameter: `/ws/notifications?token=<jwt>`. The server validates the token before accepting the connection.

---

## 9. Docker Compose & Dockerfile

### 9.1 docker-compose.yml

```yaml
services:
  api:
    build: .
    ports: ["8000:8000"]
    env_file: .env
    depends_on:
      db:
        condition: service_healthy
      redis:
        condition: service_started
    command: uvicorn main:app --host 0.0.0.0 --port 8000

  worker:
    build: .
    env_file: .env
    depends_on:
      db:
        condition: service_healthy
      redis:
        condition: service_started
    command: celery -A worker.celery_app worker --loglevel=info --concurrency=2

  db:
    image: postgres:16
    environment:
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: ${POSTGRES_DB}
    volumes:
      - pgdata:/var/lib/postgresql/data
    ports: ["5432:5432"]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER}"]
      interval: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]

volumes:
  pgdata:
```

### 9.2 Dockerfile

```dockerfile
FROM python:3.14-slim

# Install system dependencies for converters
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer libreoffice-calc libreoffice-impress \
    pandoc texlive-latex-base texlive-fonts-recommended \
    libmagic1 \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY . .

EXPOSE 8000
CMD ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

## 10. Environment Variables

```bash
# .env.example

# Database
POSTGRES_USER=pdfconverter
POSTGRES_PASSWORD=changeme
POSTGRES_DB=pdfconverter
DATABASE_URL=postgresql+psycopg2://pdfconverter:changeme@db:5432/pdfconverter

# Redis
REDIS_URL=redis://redis:6379/0

# AWS S3
AWS_ACCESS_KEY_ID=your-key
AWS_SECRET_ACCESS_KEY=your-secret
AWS_REGION=us-east-1
S3_BUCKET_NAME=pdf-converter-files
S3_PRESIGN_EXPIRY=3600           # Presigned URL expiry in seconds

# JWT
JWT_SECRET_KEY=your-jwt-secret   # Use a strong random string
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30
JWT_REFRESH_TOKEN_EXPIRE_DAYS=7

# Celery
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/1

# App
MAX_UPLOAD_SIZE_MB=100
ALLOWED_ORIGINS=http://localhost:3000
```

---

## 11. Alternative Approaches — Pros & Cons

### 11.1 Conversion Libraries

| Option | Pros | Cons |
|---|---|---|
| **LibreOffice + Pillow + Pandoc (chosen)** | Maximum format coverage; each tool is best-in-class for its domain | Large Docker image (~1GB+); three system deps to maintain |
| LibreOffice only | Single tool; handles most office formats | Can't do images or markup as well; still large image |
| Python-only (python-docx, reportlab, etc.) | No system deps; smaller image | Incomplete format support; fragile rendering for complex docs |
| Cloud API (CloudConvert, Zamzar) | No local deps; high quality | Per-conversion cost; external dependency; latency; privacy concerns |

### 11.2 Notification Strategy

| Option | Pros | Cons |
|---|---|---|
| **WebSocket + Redis pub/sub (chosen)** | True real-time; server pushes instantly; scales horizontally via Redis | More complex; requires persistent connections; need reconnection logic on client |
| SSE (Server-Sent Events) | Simpler than WebSocket; works over HTTP; auto-reconnect built-in | Unidirectional only; some proxy issues; less widespread library support in FastAPI |
| Polling (client hits GET /status) | Simplest to implement; stateless; works everywhere | Wasteful (N requests for no change); delayed updates; higher server load at scale |
| Webhooks (server calls client URL) | Good for server-to-server; decoupled | Not suitable for browser clients; requires client to expose an endpoint |

### 11.3 Storage Strategy

| Option | Pros | Cons |
|---|---|---|
| **AWS S3 + presigned URLs (chosen)** | Offloads bandwidth from API server; scalable; durable; presigned URLs keep files private | AWS dependency; presigned URL expiry management; cost for storage + transfer |
| Local filesystem | No external dependency; zero cost; simple | Doesn't scale past one server; lost on container restart without volumes; no CDN |
| MinIO (S3-compatible, self-hosted) | S3 API compatible; runs in Docker Compose; no AWS account needed | Must manage storage infrastructure; not as durable as S3 |
| Database (BYTEA / Large Object) | Everything in one place; transactional consistency | Bloats DB; slow for large files; not designed for blob storage |

### 11.4 Auth Strategy

| Option | Pros | Cons |
|---|---|---|
| **JWT with access + refresh tokens (chosen)** | Stateless; no DB lookup per request; works well with WebSocket (query param) | Can't revoke access tokens until expiry; token size grows with claims |
| Session-based (server-side sessions in Redis) | Instant revocation; small cookie | Stateful; requires Redis lookup per request; harder with WebSocket |
| OAuth2 / OpenID Connect (Google, GitHub) | No password management; trusted identity providers | External dependency; more complex flow; not all users have these accounts |
| API keys | Simple; good for service-to-service | No expiry rotation built-in; if leaked, permanent access; not ideal for end users |

### 11.5 Task Queue

| Option | Pros | Cons |
|---|---|---|
| **Celery + Redis broker (chosen)** | Mature ecosystem; retries, rate limiting, monitoring (Flower); well-documented | Complex configuration; Redis as broker can lose tasks on crash (use `acks_late`) |
| ARQ (async, Redis-based) | Async-native (fits FastAPI); lightweight; simple | Smaller ecosystem; fewer features than Celery; less battle-tested |
| Dramatiq | Simpler API than Celery; reliable; good defaults | Smaller community; less tooling |
| FastAPI BackgroundTasks | Zero additional infrastructure; built-in | No retries; no persistence; tasks lost on crash; can't scale workers independently |
| RQ (Redis Queue) | Very simple; easy to understand | Limited features; no task chaining; single-threaded workers |

---

## 12. Phased Implementation Order

### Phase 1 — Project Skeleton & Infrastructure
- Initialize project with `uv`, `pyproject.toml`, `.python-version`
- Create `Dockerfile` and `docker-compose.yml`
- Set up `config.py` with pydantic-settings loading from `.env`
- Set up logging (`config.py:setup_logging()`)
- Verify all four containers start and connect

### Phase 2 — Database & Auth
- Define SQLAlchemy models (`User`, `ConversionTask`)
- Configure Alembic; generate initial migration
- Implement auth routes: register, login, refresh
- Implement `get_current_user` dependency (JWT decode)
- Write tests for auth flow

### Phase 3 — S3 Storage Layer
- Implement `S3Client` with `boto3` (presigned upload, presigned download, delete)
- Add `POST /convert/presign-upload` endpoint
- Write tests with mocked S3 (moto or unittest.mock)

### Phase 4 — Conversion Engine
- Implement `BaseConverter` ABC
- Implement `LibreOfficeConverter`, `PillowConverter`, `PandocConverter`
- Implement converter registry
- Write unit tests for each converter with sample files

### Phase 5 — Celery Integration
- Configure Celery app and `convert_file` task
- Wire `POST /convert` → create DB task → dispatch Celery task
- Implement `GET /convert/{task_id}` and `GET /convert/{task_id}/download`
- Implement `GET /convert/history` with pagination
- Write integration tests

### Phase 6 — Real-Time Notifications
- Implement `ConnectionManager` for WebSocket tracking
- Implement Redis pub/sub listener (asyncio background task)
- Wire Celery task completion → Redis publish → WebSocket push
- Add WebSocket JWT authentication
- Write tests for notification flow

### Phase 7 — Hardening & Polish
- Add rate limiting (slowapi)
- Add request validation and file size limits
- Add CORS configuration
- Add health check endpoint (`GET /health`)
- Set up structured logging for production
- Write end-to-end tests
- Document API (FastAPI auto-generates OpenAPI/Swagger)

---

## 13. Edge Cases & Error Handling

### File Validation
- **Unsupported MIME type:** Return 415 Unsupported Media Type with list of supported types.
- **File too large:** Enforce `MAX_UPLOAD_SIZE_MB` at presigned URL generation (S3 upload policy) and validate on conversion request.
- **Corrupted file:** Converter should raise `FileConversionError`; task status → FAILED with descriptive message.
- **Empty file:** Detect zero-byte uploads; reject before dispatching to Celery.
- **Filename sanitization:** Strip path traversal characters; limit length; preserve extension for MIME detection.

### Conversion Failures
- **LibreOffice crash / hang:** `task_time_limit` kills the worker process; task retries or fails gracefully.
- **Out of memory:** Large files (100+ page presentations) may OOM. Set container memory limits; catch `MemoryError`; fail with actionable message.
- **Partial conversion:** Validate output PDF exists and is non-zero bytes before marking COMPLETED.
- **Concurrent LibreOffice instances:** LibreOffice uses a lock file per user profile. Use separate `--env UserInstallation` per worker process to avoid conflicts.

### Auth Edge Cases
- **Expired access token:** Return 401 with `token_expired` error code; client uses refresh token.
- **Expired refresh token:** Return 401; client must re-login.
- **Concurrent refresh:** Use token rotation — each refresh token is single-use. If a reused refresh token is detected, revoke all tokens for that user (potential theft).

### Storage
- **S3 upload timeout:** Client-side retry; presigned URL is still valid until expiry.
- **Presigned URL expired before download:** Client requests a new presigned download URL from `GET /convert/{task_id}/download`.
- **Orphaned S3 objects:** Periodic cleanup job (Celery beat) to delete S3 objects for FAILED tasks older than N days.

### WebSocket
- **Connection drop:** Client implements reconnection with exponential backoff. On reconnect, client fetches current task statuses via REST to catch missed updates.
- **Multiple tabs / devices:** `ConnectionManager` supports multiple WebSocket connections per user.
- **Server restart:** All WebSocket connections drop. Redis pub/sub messages during downtime are lost. Client reconnects and polls REST for current state.
- **Auth token expiry during connection:** Server can periodically validate the token and close the connection if expired, or rely on short-lived connections.

### General
- **Database connection pool exhaustion:** Use connection pool limits (`pool_size`, `max_overflow`); return 503 Service Unavailable on pool timeout.
- **Redis unavailability:** Celery tasks queue in memory briefly; notifications degrade to polling. Health check reports degraded status.
- **Race conditions:** Use database-level status transitions (e.g., `UPDATE ... WHERE status = 'PENDING'`) to prevent duplicate processing.
