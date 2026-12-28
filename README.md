# NovaCommerce — AI E-Commerce Product Recommender

> A full-stack e-commerce web application featuring dynamic, context-aware product recommendations powered by **Google Gemini Studio AI**, with persistent user sessions, interactive liking and 1–5 star ratings, collaborative filtering, and automatic PostgreSQL seeding.

[![CI](https://github.com/FadyNash2at/ai-ecommerce-product-recommender/actions/workflows/ci.yml/badge.svg)](https://github.com/FadyNash2at/ai-ecommerce-product-recommender/actions/workflows/ci.yml)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg?style=flat&logo=fastapi)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/Frontend-React_19_TypeScript-61DAFB.svg?style=flat&logo=react)](https://react.dev)
[![TailwindCSS](https://img.shields.io/badge/Styling-Tailwind_CSS-38B2AC.svg?style=flat&logo=tailwind-css)](https://tailwindcss.com)
[![PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL_16-336791.svg?style=flat&logo=postgresql)](https://www.postgresql.org)
[![Gemini](https://img.shields.io/badge/AI_Engine-Google_Gemini_Studio-8E75B2.svg?style=flat&logo=google)](https://aistudio.google.com)
[![Docker](https://img.shields.io/badge/Orchestration-Docker_Compose_v2-2496ED.svg?style=flat&logo=docker)](https://www.docker.com)

**Live demo:** https://ecommerce-frontend-5286.onrender.com  
*(free tier: the first load after ~15 minutes of inactivity can take about a minute while the backend wakes up)*

---

## 1. Project Summary

NovaCommerce is an intelligent e-commerce catalog and product recommendation engine. It combines real-time user taste profiling, item-to-item collaborative filtering, and generative AI to deliver grounded, explainable product suggestions.

### Functional Requirements & Implementation

| Requirement | Implementation Detail |
| :--- | :--- |
| **1. Display Mock Products** | A curated catalog of 24 realistic products across 4 categories (*Electronics*, *Fashion*, *Home & Kitchen*, *Sports*). The React frontend provides live category filtering, instant client-side search, sorting (*price ascending/descending*, *rating*, *newest*), and 8-item pagination. Each product includes high-contrast vector illustrations, descriptions, pricing, and average customer ratings. |
| **2. Like and/or Rate (1–5) Products** | Users can independently like (heart toggle) and rate (1–5 interactive stars) any product. Unlike other systems that conflate these actions, liking and rating are stored as distinct signals in PostgreSQL: users can like without rating, rate without liking, or both. Unliking preserves an existing rating, and clearing a rating on an unliked item cleans up the interaction record. Optimistic UI updates provide zero-latency interaction with automatic rollback and toast notification on failure. |
| **3. Grounded Gemini Recommendations** | Recommendations leverage user engagement signals (liked items and 4–5 star ratings as positive; 1–2 star ratings as negative) alongside collaborative filtering (items frequently co-liked by other sessions) and category affinity. Recommendations are strictly **grounded in catalog candidates; the backend validates every returned id and drops unknown ones**. Each recommendation includes an AI-authored explanation badge (e.g., *"Complements your wireless headphones for an elevated audio experience"*). If Gemini is unconfigured or rate-limited, an offline heuristic engine takes over automatically. |
| **4. User Sessions in PostgreSQL** | Anonymous session UUIDs are generated client-side, stored in browser `localStorage`, and synced to PostgreSQL on first engagement. The slide-over **Session Drawer** allows users to view all liked and rated products, unlike items directly, inspect recommendation history logs, rename sessions, create new sessions, switch between sessions associated with their client device, and reset sessions. |

---

## 2. Getting Started

### Prerequisites

- **Docker Desktop** or **Docker Engine** with **Docker Compose v2** (e.g., `docker compose version` >= 2.20).
- For local execution without Docker: **Python 3.12+**, **Node.js 22+**, and **npm**.
- A **Google Gemini API Key** from [Google AI Studio](https://aistudio.google.com/).

### Environment Setup

1. Clone the repository and copy the environment template:
   ```bash
   cp .env.example .env
   ```

2. Open `.env` and configure your credentials:
   - Set `GEMINI_API_KEY` to your Google AI Studio API key.
   - Set `POSTGRES_PASSWORD` to a strong secret for the PostgreSQL container.
   - (Optional) Adjust `GEMINI_MODEL` (defaults to `gemini-3.5-flash-lite`).

> **Corporate Proxy & SSL Certificates Note**:  
> If Docker image building fails behind a corporate proxy with `CERTIFICATE_VERIFY_FAILED` or `"self-signed certificate in certificate chain"`, place your corporate root CA certificate(s) in PEM format (`*.crt`) into `backend/certs/` and `frontend/certs/` prior to building. The Dockerfiles automatically install any present `.crt` files into system and Node certificate stores. Both folders contain `.gitkeep` files and all `*.crt` files are git-ignored. Building without custom certificates (folders empty) works out of the box.

---

## 3. How to Run

### Full Stack with Docker Compose

Launch the complete application stack (PostgreSQL database, FastAPI backend, and Nginx reverse proxy serving the React SPA):

```bash
docker compose up --build
```

Once all containers are healthy:
- **Web Application**: [http://localhost:3000](http://localhost:3000)
- **FastAPI Interactive API Docs (Swagger)**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **API Health Check**: [http://localhost:3000/api/health](http://localhost:3000/api/health) (or [http://localhost:8000/health](http://localhost:8000/health))

### Development Mode (Live Reload)

To mount backend source code into the running container with Uvicorn `--reload` enabled:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

### Running Automated Tests

Run the complete backend test suite against an isolated, in-memory PostgreSQL instance with Gemini calls strictly mocked:

```bash
docker compose -f docker-compose.test.yml up --build --abort-on-container-exit --exit-code-from tests
docker compose -f docker-compose.test.yml down -v
```

- Executes **73 integration test cases** with approximately **90% code coverage**.
- Runs against a throwaway PostgreSQL 16 container backed by a Linux `tmpfs` RAM disk for maximum execution speed.
- Uses a dedicated Docker Compose project name (`ecommerce-test`) so it never interferes with development containers or persistent volumes.
- Autouse safety fixtures strictly forbid real Google GenAI client instantiation.

### Continuous Integration (CI)

Automated GitHub Actions workflow (`.github/workflows/ci.yml`) runs on every push and pull request to `main`:
- **`backend-tests`**: Executes the 73 integration test cases against an ephemeral PostgreSQL container via Docker Compose with Gemini mocked.
- **`frontend`**: Validates the React application using `npm ci`, Oxlint linting, and production TypeScript + Vite build.
- **`docker-build`**: Builds production images, boots the full Compose stack with an ephemeral CI configuration, and runs API and static asset smoke tests.

### Stopping Services

- Stop containers while preserving database volume:
  ```bash
  docker compose down
  ```
- Stop containers and remove the database volume:
  ```bash
  docker compose down -v
  ```

### Local Mode without Docker (SQLite)

For rapid offline development, native launcher scripts are provided. Local mode defaults to a zero-configuration SQLite database (`ecommerce.db`).

- **PowerShell (Windows)**:
  ```powershell
  .\run-local.ps1
  ```
- **Command Prompt (Windows)**:
  ```cmd
  run-local.bat
  ```
- **Manual Bash (Linux/macOS)**:
  ```bash
  # Terminal 1 - Backend
  cd backend
  python -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  python -m alembic upgrade head
  python -m uvicorn app.main:app --reload --port 8000

  # Terminal 2 - Frontend
  cd frontend
  npm install
  npm run dev
  ```

### Production Deployment

Deploy NovaCommerce to a public Linux server with automatic Let's Encrypt HTTPS via Caddy reverse proxy, rate-limited API access, and internal-only application services.

- **Architecture**:
  ```
  Internet -> Caddy (:80 / :443, automatic Let's Encrypt HTTPS)
             -> frontend (Nginx :80 internal)
             -> /api -> backend (:8000 internal)
             -> db (:5432 internal)
  ```
  Only Caddy publishes ports to the host network (`80` and `443`). The backend (8000), database (5432), and interactive FastAPI Swagger `/docs` are completely private and inaccessible from the public Internet.

- **Requirements**:
  - A Linux host running Docker Engine and Docker Compose v2.24+ (required for `!reset`).
  - A registered domain name or free dynamic DNS hostname (e.g., `myshop.duckdns.org`) with DNS A/AAAA records pointing to the server's public IP.
  - Inbound firewall ports `80` (HTTP) and `443` (HTTPS) open.

- **Server `.env` Configuration**:
  Configure production values and secure file permissions:
  ```bash
  cp .env.example .env
  chmod 600 .env
  ```
  Required environment variables:
  - `DOMAIN`: Your public domain pointing to the host (e.g., `shop.example.com`). Caddy issues certificates for this domain and the backend sets `CORS_ORIGINS` to `https://${DOMAIN}`.
  - `ACME_EMAIL`: Your email address for Let's Encrypt TLS certificate expiration and maintenance notices.
  - `POSTGRES_PASSWORD`: A cryptographically secure secret (generate with `openssl rand -base64 32`).
  - `GEMINI_API_KEY`: A production Google Gemini API key from AI Studio.
  - `DEBUG_AI`: Set to `false` (enforced by `docker-compose.prod.yml`).
  - Leave `certs/` empty (cloud servers do not require corporate root CA injection).

- **Start Production Stack**:
  ```bash
  docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
  ```

- **Zero-Downtime Updates & Rollbacks**:
  - **Update**: Pull latest code and re-deploy:
    ```bash
    git pull && docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
    ```
  - **Rollback**: Check out a previous tag/commit and re-deploy:
    ```bash
    git checkout v1.0 && docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
    ```

- **Nginx Rate Limiting**:
  - `/api/recommendations`: Limited to **20 requests/minute** per client IP (burst of 10 with `nodelay`).
  - General `/api/*`: Limited to **10 requests/second** per client IP (burst of 40 with `nodelay`).
  - Exceeding limits triggers an `HTTP 429 Too Many Requests` response, cleanly displayed in the React UI with user-friendly toast notifications.

- **Automated Database Backups & Restore**:
  - **Daily Backup Script**: `./deploy/backup.sh` runs `pg_dump`, compresses output with `gzip` to `backups/ecommerce_YYYY-MM-DD_HHMM.sql.gz`, and automatically prunes backups older than 14 days.
  - **Crontab Example** (runs daily at 03:00 UTC):
    ```cron
    0 3 * * * /path/to/app/deploy/backup.sh >> /path/to/app/backups/backup.log 2>&1
    ```
  - **Database Restore** (*overwrites existing database*):
    ```bash
    gunzip -c backups/<file>.sql.gz | docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
    ```

### Deploying on Render (free tier)

Deploy NovaCommerce directly to [Render.com](https://render.com) using the included Infrastructure-as-Code Blueprint (`render.yaml`). A live deployment is available at [https://ecommerce-frontend-5286.onrender.com](https://ecommerce-frontend-5286.onrender.com).

- **Architecture**:
  ```
  Client Browser -> Render Static Site (ecommerce-frontend)
                 -> /api/* rewrite (same-origin, no CORS needed)
                 -> Render Docker Web Service (ecommerce-backend :8000)
                 -> Render PostgreSQL Database (ecommerce-db :5432)
  ```
  The frontend is hosted as a high-performance static site (`frontend/dist`), while the backend runs as a containerized web service connected to a managed PostgreSQL instance. Nginx is not used on Render; path routing is handled by Render's built-in static rewrite rules (`/api/*` -> backend URL, `/*` -> `/index.html`), keeping all client API requests same-origin.

- **Blueprint Deployment Steps**:
  1. Push your repository to GitHub or GitLab.
  2. In the Render Dashboard, click **New** -> **Blueprint**.
  3. Connect your repository and select the repository branch. Render parses `render.yaml` and detects the database and two web services.
  4. Enter your `GEMINI_API_KEY` when prompted under environment variables (it is marked `sync: false` for secret safety).
  5. Click **Apply** to provision the database, build the Docker backend image, compile the frontend, and deploy all services.

- **Service URL Suffixes**:
  Render assigns URLs based on service names (e.g. `ecommerce-frontend.onrender.com` and `ecommerce-backend.onrender.com`). If Render appends random suffixes to your service names (e.g. `ecommerce-backend-abc1.onrender.com`), update:
  - The static site rewrite destination in `render.yaml` or the Render Dashboard under **Redirects/Rewrites** to point to the actual backend URL.
  - The `CORS_ORIGINS` environment variable on the backend service to match your actual frontend URL.

- **Free-Tier Limits & Considerations**:
  - **15-Minute Idle Sleep**: Free web services spin down after 15 minutes of inactivity. Incoming requests will trigger a cold start taking ~1 minute.
  - **30-Day Free Database Expiry**: Render's free PostgreSQL instance expires after 30 days and does not include automated backups or persistence beyond the trial.
  - **No Nginx Rate Limiting**: Nginx is omitted in Render static hosting, so the Nginx rate-limiting rules (`/api/recommendations` 20 r/m, `/api/*` 10 r/s) do not apply.

---

## 4. API Routes and Usage

The FastAPI backend exposes all REST endpoints under the `/api` prefix.

### Client Identification Headers

- `X-Session-ID` *(optional / auto-generated)*: UUID identifying the current shopping session. If omitted on endpoints requiring a session, an anonymous session is automatically created and returned.
- `X-Client-ID` *(optional / auto-generated)*: UUID identifying the client device or browser profile across multiple sessions. Required by `GET /api/user/sessions`.

### Complete Endpoint Reference

| Method | Endpoint | Description | Query / Body Parameters | Required Headers |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health`, `/api/health` | System and database health status | None | None |
| `GET` | `/api/products` | Paginated catalog with filters and sort | `category` (str), `search` (str), `sort_by` (`price_asc`, `price_desc`, `rating`, `newest`), `page` (int, default 1), `page_size` (int, default 8) | `X-Session-ID` (optional) |
| `GET` | `/api/products/categories` | Distinct catalog category names | None | None |
| `GET` | `/api/products/{id}` | Detailed product information | Path: `id` (int) | `X-Session-ID` (optional) |
| `GET` | `/api/products/{id}/also-liked` | Collaborative filtering: co-liked items | Path: `id` (int), Query: `limit` (int, 1–10, default 4) | `X-Session-ID` (optional) |
| `POST` | `/api/products/like` | Toggle product like state | Body: `{"product_id": int, "is_liked": bool}` | `X-Session-ID` (optional) |
| `POST` | `/api/products/rate` | Record or clear 1–5 star rating | Body: `{"product_id": int, "rating": int \| null}` | `X-Session-ID` (optional) |
| `GET` | `/api/interactions/{session_id}`| Eagerly loaded session interaction history | Path: `session_id` (UUID) | None |
| `GET` | `/api/recommendations` | Session-aware AI recommendations | Query: `session_id` (UUID), `limit` (int, 1–10, default 4), `refresh` (bool, default false) | `X-Session-ID` (optional) |
| `POST` | `/api/recommendations` | Stateless recommendations from explicit item IDs | Body: `{"product_ids": [int], "session_id": UUID \| null, "limit": int, "refresh": bool}` | `X-Session-ID` (optional) |
| `GET` | `/api/user/session` | Inspect active session, liked and rated lists | Query: `session_id` (optional UUID) | `X-Session-ID` (optional) |
| `POST` | `/api/user/session` | Create or resume a user session | Body: `{"session_id": UUID \| null, "client_id": UUID \| null, "display_name": str \| null}` | `X-Session-ID` (optional), `X-Client-ID` (optional) |
| `GET` | `/api/user/session/history` | Paginated AI recommendation log for session | Query: `session_id` (optional UUID), `limit` (int, default 20), `offset` (int, default 0) | `X-Session-ID` (optional) |
| `GET` | `/api/user/sessions` | List all sessions created by this client device | None | `X-Client-ID` (required) |
| `POST` | `/api/user/session/reset` | Clear all likes, ratings, and logs for session | Query: `session_id` (optional UUID) | `X-Session-ID` (optional) |

---

### Curl Usage Examples

#### 1. Stateless Recommendations (`POST /api/recommendations`)
Request recommendations based on an explicit list of product IDs without requiring a pre-existing session:

```bash
curl -X POST "http://localhost:3000/api/recommendations" \
  -H "Content-Type: application/json" \
  -d '{"product_ids": [1, 3, 7], "limit": 4}'
```

*Sample Response:*
```json
{
  "recommendations": [
    {
      "id": 2,
      "title": "Aura Ultra Wireless Noise-Canceling Headphones",
      "category": "Electronics",
      "price": 299.99,
      "description": "Premium wireless over-ear headphones with active noise cancellation.",
      "rating": 4.8,
      "reviews_count": 312,
      "image_url": "/products/product-2.svg",
      "is_liked": false,
      "user_rating": null,
      "ai_explanation": "Complements your ergonomic mouse and keyboard for a premium desk setup."
    }
  ],
  "based_on_product_ids": [1, 3, 7],
  "source": "gemini",
  "cached": false,
  "metadata": {
    "total_catalog_size": 24,
    "user_likes_count": 0,
    "collaborative_candidates": [2, 4],
    "content_candidates": [5, 8],
    "gemini_latency_ms": 420.5
  }
}
```

#### 2. Liking a Product (`POST /api/products/like`)
Toggle like status for product ID 1 on a specific session:

```bash
curl -X POST "http://localhost:3000/api/products/like" \
  -H "Content-Type: application/json" \
  -H "X-Session-ID: 550e8400-e29b-41d4-a716-446655440000" \
  -d '{"product_id": 1, "is_liked": true}'
```

#### 3. Rating a Product (`POST /api/products/rate`)
Submit a 5-star rating for product ID 3:

```bash
curl -X POST "http://localhost:3000/api/products/rate" \
  -H "Content-Type: application/json" \
  -H "X-Session-ID: 550e8400-e29b-41d4-a716-446655440000" \
  -d '{"product_id": 3, "rating": 5}'
```

---

## 5. Frontend & Backend Overview

### Architecture Diagram

```mermaid
graph TD
    Browser([Client Browser / SPA]) -->|HTTP :3000| Nginx[Nginx Reverse Proxy :3000<br/>Static Assets & SPA Router]
    Nginx -->|Proxy /api/*| FastAPI[FastAPI Backend :8000<br/>Python 3.12 Async Engine]
    
    subgraph Storage Tier
        FastAPI -->|asyncpg connection pool| Postgres[(PostgreSQL 16 DB :5432<br/>Volume: pgdata)]
    end

    subgraph External Services
        FastAPI -->|HTTPS Structured JSON| Gemini[Google Gemini Studio API<br/>Model: gemini-3.5-flash-lite]
    end
```

### Recommendation Pipeline

```mermaid
flowchart TD
    Req[Incoming Recommendation Request] --> CacheCheck{Cache Hit?}
    CacheCheck -->|Yes & refresh=false| ReturnCache[Return Cached Response]
    CacheCheck -->|No or refresh=true| SingleFlight{In-Flight Request Exists?}
    SingleFlight -->|Yes| AwaitFlight[Join and Await Shared Future]
    SingleFlight -->|No| CandidateGen[Candidate Generation]
    
    CandidateGen --> Collab[Collaborative Filtering Engine<br/>Co-liked Products]
    CandidateGen --> Content[Content-Based Category & Keyword Affinity]
    
    Collab & Content --> CandidateList[Deduplicated Candidate Pool]
    CandidateList --> CircuitCheck{Gemini Available & Cooldown Clear?}
    
    CircuitCheck -->|No / 429 Active| OfflineFallback[Offline Heuristic Recommender]
    CircuitCheck -->|Yes| GeminiCall[Gemini Studio Structured Ranking]
    
    GeminiCall --> Validate{Validate Returned IDs against Catalog}
    Validate -->|Valid IDs| TopUpCheck{Count >= Requested Limit?}
    Validate -->|Gemini Error / Timeout| OfflineFallback
    
    TopUpCheck -->|Yes| FormResponse[Attach AI Explanation Badges]
    TopUpCheck -->|No| HeuristicTopUp[Top-Up with Trending Candidates] --> FormResponse
    
    OfflineFallback --> FormResponse
    FormResponse --> WriteCache[Store in In-Memory LRU Cache]
    WriteCache --> WriteLog[Write Recommendation Log to DB]
    WriteLog --> ClientResp[Return RecommendationResponse]
```

### Current Repository Structure

```
.
├── .env.example                       # Documented environment variables template
├── .gitignore                         # Git exclusion rules
├── docker-compose.yml                 # Production full-stack orchestration
├── docker-compose.dev.yml             # Hot-reload development overlay
├── docker-compose.test.yml            # Isolated throwaway PostgreSQL test suite
├── README.md                          # Master project documentation
├── run-local.bat                      # Windows CMD local launcher (SQLite)
├── run-local.ps1                      # Windows PowerShell local launcher (SQLite)
│
├── backend/
│   ├── alembic.ini                    # Alembic migration configuration
│   ├── Dockerfile                     # Multi-stage build (base, test, runtime)
│   ├── .dockerignore                  # Docker build exclusions
│   ├── pytest.ini                     # Pytest async and warning configurations
│   ├── requirements.txt               # Pinned production Python dependencies
│   ├── requirements-dev.txt           # Pinned testing dependencies
│   ├── certs/
│   │   └── .gitkeep                   # Corporate root CA certs destination (*.crt)
│   ├── alembic/
│   │   ├── env.py                     # Async database migration runner
│   │   ├── README                     # Alembic documentation
│   │   ├── script.py.mako             # Migration script template
│   │   └── versions/                  # Database migration revisions
│   │       ├── 0001_initial_schema.py
│   │       ├── 0002_separate_like_and_rating.py
│   │       ├── 0003_synthetic_sessions.py
│   │       └── 0004_session_history.py
│   ├── app/
│   │   ├── main.py                    # FastAPI entrypoint, lifespan & error handlers
│   │   ├── config.py                  # Pydantic v2 application settings
│   │   ├── database.py                # Async SQLAlchemy engine & session factory
│   │   ├── db_utils.py                # Synthetic session protection utilities
│   │   ├── models.py                  # SQLAlchemy declarative ORM entities
│   │   ├── schemas.py                 # Pydantic request/response schemas
│   │   ├── seed.py                    # Catalog & synthetic persona seeding logic
│   │   ├── mock_products.json         # Master seed data for 24 products
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   ├── deps.py                # Dependency injection & session validators
│   │   │   ├── products.py            # Catalog query, search, and detail routes
│   │   │   ├── interactions.py        # Like/rate commands & session history
│   │   │   ├── session.py             # Session management, reset, and lists
│   │   │   └── recommendations.py     # Gemini & heuristic recommendation routes
│   │   └── services/
│   │       ├── __init__.py
│   │       ├── cache.py               # In-memory TTL recommendation cache
│   │       ├── collaborative.py       # SQL-based co-like item analysis
│   │       └── recommender.py         # Gemini orchestration & fallback engine
│   └── tests/
│       ├── __init__.py
│       ├── conftest.py                # Pytest fixtures, DB reset & Gemini guard
│       └── test_api.py                # 73 automated integration test cases
│
└── frontend/
    ├── Dockerfile                     # Multi-stage build (Node build -> Nginx Alpine)
    ├── .dockerignore                  # Docker build exclusions
    ├── eslint.config.js               # ESLint configuration
    ├── index.html                     # HTML5 entrypoint with Inter typography
    ├── nginx.conf                     # Nginx SPA routing & reverse proxy config
    ├── package.json                   # Pinned frontend dependencies
    ├── package-lock.json              # Deterministic npm dependency tree
    ├── postcss.config.js              # PostCSS configuration for Tailwind
    ├── tailwind.config.js             # Tailwind CSS design system tokens
    ├── tsconfig.json                  # Master TypeScript project reference
    ├── tsconfig.app.json              # Application TypeScript configuration
    ├── tsconfig.node.json             # Vite build TypeScript configuration
    ├── vite.config.ts                 # Vite bundler & local dev server configuration
    ├── certs/
    │   └── .gitkeep                   # Corporate root CA certs destination (*.crt)
    ├── public/
    │   └── products/                  # 24 production SVG product vector images
    └── src/
        ├── App.tsx                    # Top-level state coordinator & layout
        ├── main.tsx                   # React 19 root with ErrorBoundary & ToastProvider
        ├── index.css                  # Tailwind utility layer & scrollbar styling
        ├── types/
        │   └── index.ts               # Shared TypeScript data models & contracts
        ├── services/
        │   └── api.ts                 # Type-safe Fetch client with timeout & ApiError
        └── components/
            ├── AIInspectorModal.tsx   # Modal displaying raw Gemini prompts & metadata
            ├── ErrorBoundary.tsx      # React class error boundary with reload action
            ├── Navbar.tsx             # Header bar with live search & session launcher
            ├── ProductCard.tsx        # Card with like button, rating bar, and modal hook
            ├── ProductDetailsModal.tsx# Product modal with "Users also liked" carousel
            ├── ProductGrid.tsx        # Responsive grid with categories, sorting & pagination
            ├── RecommendationsSection.tsx # AI recommendation shelf with explanation badges
            ├── SessionDrawer.tsx      # Slide-over panel for sessions, likes & history
            └── Toast.tsx              # Accessible status toasts with auto-dismiss
```

---

## 6. Data Schema

### Entity-Relationship Diagram

```mermaid
erDiagram
    products ||--o{ interactions : "has"
    sessions ||--o{ interactions : "records"
    sessions ||--o{ recommendation_logs : "logs"

    products {
        int id PK
        string title
        string category
        float price
        text description
        float rating
        int reviews_count
        string image_url
        datetime created_at
    }

    sessions {
        string id PK "UUID string"
        datetime created_at
        datetime last_active_at
        boolean is_synthetic
        string client_id "Indexed"
        string display_name
    }

    interactions {
        int id PK
        string session_id FK
        int product_id FK
        boolean is_liked
        int user_rating "1 to 5"
        datetime created_at
        datetime updated_at
    }

    recommendation_logs {
        int id PK
        string session_id FK "Nullable"
        json recommended_product_ids
        string source
        datetime created_at
    }
```

### Table Definitions

1. **`products`**: Represents the product catalog.
   - `id` (`Integer`, PK, auto-incrementing): Unique identifier.
   - `title` (`String(200)`, NOT NULL): Product name.
   - `category` (`String(100)`, NOT NULL, indexed): Department or category.
   - `price` (`Float`, NOT NULL): Item price in USD.
   - `description` (`Text`, NOT NULL): Full product marketing description.
   - `rating` (`Float`, NOT NULL, default 0.0): Aggregate catalog rating.
   - `reviews_count` (`Integer`, NOT NULL, default 0): Total customer reviews.
   - `image_url` (`String(500)`, NOT NULL): Relative URL path to SVG image asset.
   - `created_at` (`DateTime`, server_default `now()`): Creation timestamp.

2. **`sessions`**: Represents shopping sessions.
   - `id` (`String(36)`, PK): Canonical UUID string.
   - `created_at` (`DateTime`, server_default `now()`): First engagement time.
   - `last_active_at` (`DateTime`, onupdate `now()`): Most recent user activity.
   - `is_synthetic` (`Boolean`, default false): Protects read-only demo personas.
   - `client_id` (`String(36)`, nullable, indexed): Hardware / browser client identifier.
   - `display_name` (`String(100)`, nullable): User-editable custom session name.

3. **`interactions`**: Represents user affinity and rating events.
   - `id` (`Integer`, PK): Unique interaction ID.
   - `session_id` (`String(36)`, FK -> `sessions.id`, cascade delete, indexed).
   - `product_id` (`Integer`, FK -> `products.id`, cascade delete, indexed).
   - `is_liked` (`Boolean`, default false): Explicit heart toggle state.
   - `user_rating` (`Integer`, nullable): Explicit 1–5 star rating.
   - `created_at` / `updated_at` (`DateTime`): Timestamp tracking.
   - *Constraint*: `UNIQUE(session_id, product_id)`.

4. **`recommendation_logs`**: Tracks generated recommendations over time.
   - `id` (`Integer`, PK): Unique log ID.
   - `session_id` (`String(36)`, FK -> `sessions.id`, cascade delete, nullable).
   - `recommended_product_ids` (`JSON`, NOT NULL): Array of product IDs suggested.
   - `source` (`String(50)`, NOT NULL): Origin engine (`gemini`, `fallback_heuristic`, `cache`).
   - `created_at` (`DateTime`, server_default `now()`): Log creation timestamp.

### Behavioral Signal Rules

The recommendation engine interprets interaction records as follows:
- **Positive Interest Signal**: Any product where `is_liked == true` OR `user_rating >= 4`.
- **Negative Aversion Signal**: Any product where `user_rating <= 2` AND `is_liked == false`.
- **Neutral / Excluded Signal**: Rating of 3 without a like, or unrated / unliked products.

Positive products form the input basis for Gemini prompts and collaborative filtering. Negative products are explicitly filtered out so they are never recommended back to the user.

### Database Migrations

Database schema versioning is managed with Alembic:
- **`0001_initial_schema`**: Created base tables for `products`, `sessions`, and `interactions`.
- **`0002_separate_like_and_rating`**: Decoupled likes and ratings into distinct `is_liked` and `user_rating` columns.
- **`0003_synthetic_sessions`**: Added `is_synthetic` column to `sessions` to protect demo personas against mutation or deletion.
- **`0004_session_history`**: Added `client_id` and `display_name` to `sessions`, and created the `recommendation_logs` audit table.

To create and apply a new migration during development:
```bash
docker compose exec backend alembic revision --autogenerate -m "describe_change"
docker compose exec backend alembic upgrade head
```

---

## 7. Gemini Studio Integration

### Google GenAI SDK & Response Schemas

NovaCommerce interfaces directly with Google Gemini Studio using the official `google-genai` SDK and the model specified in `GEMINI_MODEL` (default: `gemini-3.5-flash-lite`).

The integration requests structured JSON output using Pydantic response schemas:

```json
{
  "recommended_product_ids": [2, 14, 18, 22],
  "explanations": {
    "2": "Matches your interest in active noise cancellation and premium audio.",
    "14": "Pairs seamlessly with your ergonomic workspace accessories."
  }
}
```

### Security & API Key Isolation

- **Zero Client Exposure**: The Gemini API key resides strictly in the backend `.env` configuration file. It is never transmitted to the browser, rendered in HTML, logged in telemetry, or embedded in URLs.
- **Client Transparency**: The frontend inspects AI decisions and metadata strictly through the backend's `/api/recommendations` response payload or the interactive **AI Inspector Modal**.

### Grounding, Guardrails & Top-Up

- **Catalog Candidate Grounding**: The system is grounded in catalog candidates; the backend validates every returned id and drops unknown ones. Gemini is only allowed to pick from candidates generated by collaborative filtering and category matching.
- **Candidate Top-Up**: If Gemini returns fewer valid items than the requested limit (e.g., due to filtering or invalid IDs), the backend automatically tops up the recommendations with trending, highly-rated items from the catalog.
- **Offline Heuristic Fallback**: If the Gemini API key is missing, times out (`GEMINI_TIMEOUT_SECONDS`), or triggers an HTTP 429 quota error, the service gracefully falls back to a deterministic category-and-popularity ranking algorithm with zero user interruption.

### Performance & Quota Optimization

- **Client-Side Debouncing**: The React frontend enforces a **1500 ms debounce** window on interaction changes. Rapidly liking or rating multiple products cancels pending timers and fires only a single API recommendation request once the user pauses.
- **Backend Single-Flight Deduplication**: Concurrent identical recommendation requests share a single in-flight asynchronous Gemini call via an in-memory lock map, preventing redundant API calls for identical session states.
- **In-Memory Cache & Manual Refresh**: Successful recommendations are cached in an in-memory LRU cache (`RECOMMENDATION_CACHE_TTL_SECONDS`). Passing `refresh=true` (via the UI "Refresh" button) bypasses the cache to fetch a fresh set of suggestions.
- **HTTP 429 Circuit Breaker & Cooldown**: When an upstream rate limit is encountered, the backend enters a **60-second cooldown** (`GEMINI_COOLDOWN_SECONDS`), automatically serving heuristic recommendations and preserving API quota without waiting for repeated failures.
- **AI Debug Inspection (`DEBUG_AI`)**: Setting `DEBUG_AI=true` exposes the exact prompt sent to Gemini, raw LLM JSON text, and timing diagnostics in the recommendation metadata for auditing.

### Synthetic Demo Personas

Collaborative filtering requires a population of user sessions to establish co-engagement patterns. NovaCommerce automatically seeds **6 distinct synthetic shopping personas** across **18 pre-configured sessions**:

1. **Tech Enthusiast**: High affinity for noise-canceling headphones, mechanical keyboards, and 4K webcams.
2. **Fitness & Wellness Buff**: High affinity for yoga mats, stainless steel water bottles, and resistance bands.
3. **Urban Fashionista**: High affinity for leather tote bags, denim jackets, and minimalist sunglasses.
4. **Home Barista & Gourmet**: High affinity for French press coffee makers, electric kettles, and chef knives.
5. **Modern Remote Worker**: High affinity for laptop stands, ergonomic desk pads, and desk lamps.
6. **Outdoor Adventurer**: High affinity for hiking daypacks, camping lanterns, and thermal travel mugs.

- **Deterministic & Idempotent**: Generated using `uuid.uuid5` with a fixed namespace, guaranteeing identical session IDs and interaction maps across database restarts.
- **Read-Only Protection**: Flagged with `is_synthetic=True`. Any attempt to like, rate, rename, or reset a synthetic session returns HTTP 403 Forbidden (`"Synthetic demo sessions are read-only"`).
- **Controlled by Environment**: Enabled by default; can be disabled by setting `SEED_SYNTHETIC_USERS=false`.

---

## 8. Limitations & Known Issues

1. **Anonymous Session Model**: Sessions rely on client-side UUIDs stored in browser `localStorage`. While convenient for instant demonstration without registration, clearing browser storage deletes the local session reference (the data remains in the database, but can no longer be accessed from that browser).
2. **Synthetic Collaborative Baseline**: In a fresh installation without real users, item-to-item collaborative filtering ("Users who liked this also liked") relies on the 6 pre-seeded synthetic personas.
3. **In-Memory Cache Scope**: The recommendation cache is stored in backend process memory. It is not shared across multiple Uvicorn worker processes or clustered backend containers, and resets on backend restart. A production deployment would replace this with Redis.
4. **Gemini Free-Tier Rate Limits**: Google AI Studio's free tier imposes queries-per-minute (QPM) thresholds. The backend gracefully catches HTTP 429 responses and triggers its 60-second cooldown, but frequent rapid manual refreshes will temporarily serve heuristic fallback suggestions.
5. **Specification Terminology Mapping**: The project brief references "saved itineraries". In this e-commerce context, this has been implemented as saved shopping sessions and paginated recommendation history logs (`/api/user/session/history`).
6. **Local Development Exposure**: Not production-hardened yet: no HTTPS, backend port 8000 and the database port (127.0.0.1) are published for local development.

---

## Environment Variables Reference

| Variable Name | Default Value | Consumed By | Description |
| :--- | :--- | :--- | :--- |
| `GEMINI_API_KEY` | `""` | Backend | Google Gemini Studio API Key from AI Studio. Leave empty to use heuristic engine. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Backend | Gemini model identifier used for structured recommendations. |
| `POSTGRES_USER` | `ecommerce_user` | PostgreSQL, Backend | Database username for PostgreSQL container. |
| `POSTGRES_PASSWORD`| *(required)* | PostgreSQL, Backend | Database user password. Must be set in `.env`. |
| `POSTGRES_DB` | `ecommerce_db` | PostgreSQL, Backend | Database name for PostgreSQL container. |
| `DATABASE_URL` | `sqlite+aiosqlite:///./ecommerce.db` | Backend | Async SQLAlchemy connection URL (overridden by Compose for PostgreSQL). |
| `DB_NULLPOOL` | `false` | Backend *(tests only)* | When `true`, disables connection pooling (required for pytest async event loops). |
| `SEED_SYNC_PRODUCTS`| `false` | Backend | If `true`, upserts products from `mock_products.json` on startup. |
| `SEED_SYNTHETIC_USERS`| `true` | Backend | If `true`, seeds the 18 synthetic persona sessions and interactions at startup. |
| `RECOMMENDATION_CACHE_TTL_SECONDS`| `600` | Backend | Time-to-live in seconds for recommendation cache entries (0 disables cache). |
| `RECOMMENDATION_CACHE_MAX_ENTRIES`| `500` | Backend | Maximum number of cache entries retained in memory before LRU eviction. |
| `GEMINI_TIMEOUT_SECONDS` | `10.0` | Backend | Timeout threshold in seconds for Gemini API network calls. |
| `GEMINI_COOLDOWN_SECONDS`| `60` | Backend | Cooldown period in seconds following an HTTP 429 rate limit error. |
| `DEBUG_AI` | `false` | Backend | If `true`, includes raw prompt text and LLM JSON output in recommendation metadata. |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173` | Backend | Comma-separated list of allowed origins for cross-origin requests. Read from `.env`. |
| `VITE_API_BASE_URL`| `""` | Frontend *(Docker: empty)*| API base URL for frontend fetch calls (leave empty when proxied via Nginx). |
| `DOMAIN` | `""` | Caddy, Backend CORS *(prod)* | Public domain name for Caddy automatic HTTPS and backend CORS headers (e.g. `myshop.duckdns.org`). |
| `ACME_EMAIL` | `""` | Caddy *(prod)* | Email address for Let's Encrypt automated TLS certificate renewal notifications. |
| `PORT` | `8000` | Backend *(Render)* | Server port set by Render; defaults to 8000. |
