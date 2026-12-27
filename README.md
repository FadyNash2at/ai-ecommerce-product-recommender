# NovaCommerce — AI E-Commerce Product Recommender v1.0

> A production-grade, containerized Full-Stack E-Commerce web application featuring dynamic, context-aware product recommendations powered by **Google Gemini Studio AI**, with persistent sessions, interactive rating/liking actions, and automatic PostgreSQL seeding.

[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg?style=flat&logo=fastapi)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/Frontend-React_18_TypeScript-61DAFB.svg?style=flat&logo=react)](https://react.dev)
[![PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL_16-336791.svg?style=flat&logo=postgresql)](https://www.postgresql.org)
[![Gemini](https://img.shields.io/badge/AI_Engine-Google_Gemini_Studio-8E75B2.svg?style=flat&logo=google)](https://aistudio.google.com)
[![Docker](https://img.shields.io/badge/Orchestration-Docker_Compose-2496ED.svg?style=flat&logo=docker)](https://www.docker.com)

---

## 1. System Architecture

```mermaid
graph TD
    User([User Browser]) -->|HTTP / JSON| Nginx[Frontend: Nginx / React SPA<br/>Port 3000 / 5173]
    Nginx -->|Reverse Proxy /api/| FastAPI[Backend: FastAPI Async Engine<br/>Port 8000]
    
    subgraph Data & Persistence
        FastAPI -->|Async SQLAlchemy / asyncpg| Postgres[(PostgreSQL 16 DB<br/>Named Volume: pgdata)]
    end

    subgraph Intelligence Layer
        FastAPI -->|Prompt with Catalog & Likes| Gemini[Google Gemini Studio API<br/>Model: gemini-3.5-flash-lite]
        Gemini -->|Structured JSON Badges| FastAPI
    end
```

### Architectural Highlights
- **Zero-Hallucination Grounding**: The candidate catalog passed to Gemini strictly constrains the model. The prompt enforces picking exact product IDs from the database, completely eliminating fabricated products.
- **Explainable AI (XAI)**: Every recommendation comes with an AI-authored explanation badge (e.g. *"Complements your noise-cancelling headphones for an elevated workstation setup"*).
- **Cold-Start Resilience**: When a user arrives with 0 likes, the system automatically falls back to trending, highly-rated items. If no Gemini API key is configured, a content-based heuristic recommender keeps the application fully functional with zero crashes.
- **Anonymous Session Continuity**: User engagement (likes and ratings) is linked to a persistent UUID stored in browser `localStorage` and synchronized with the PostgreSQL database.

---

## 2. Technology Stack

| Layer | Technology | Key Libraries & Role |
| :--- | :--- | :--- |
| **Frontend** | React 18, Vite, TypeScript | TailwindCSS, Lucide React icons, Native Fetch client |
| **Backend** | Python 3.12, FastAPI | SQLAlchemy 2.0 (Async), Asyncpg, Aiosqlite, Pydantic v2, Uvicorn, HTTPX |
| **Database** | PostgreSQL 16 (or SQLite locally) | Docker named volume `pgdata:/var/lib/postgresql/data` |
| **AI Integration**| Google Gemini Studio | `gemini-3.5-flash-lite` with structured JSON output (`google-genai` SDK) |
| **Deployment** | Docker & Docker Compose | Multi-stage Dockerfile for React (Node 22 -> Nginx Alpine) & Python 3.12 slim |

---

## 3. Directory Structure

```
e_commerce-project/
├── .env.example              # Environment variables template
├── .gitignore                # Git ignore rules
├── docker-compose.yml        # Docker Compose configuration (Postgres, Backend, Frontend)
├── README.md                 # Complete project documentation
│
├── backend/
│   ├── Dockerfile            # Production Python container specification
│   ├── requirements.txt      # Pinned Python dependencies
│   ├── pytest.ini            # Async testing configuration
│   ├── tests/
│   │   └── test_api.py       # Integration tests (Health, Products, Likes, Recommendations)
│   └── app/
│       ├── main.py           # FastAPI application entrypoint & lifecycle hooks
│       ├── config.py         # Pydantic v2 Settings configuration
│       ├── database.py       # Async SQLAlchemy engine & session dependency
│       ├── models.py         # DB Entities (Product, Session, Interaction)
│       ├── schemas.py        # Pydantic validation & response schemas
│       ├── seed.py           # Automatic DB initialization & catalog seeder
│       ├── mock_products.json# Curated catalog of 24 realistic products
│       ├── api/
│       │   ├── products.py   # Catalog endpoints with category/search/sort & like state
│       │   ├── interactions.py # Like toggles & 1-5 star rating recorder
│       │   ├── session.py    # Session retrieval, inspection, and reset
│       │   └── recommendations.py # Gemini AI recommendation endpoints
│       └── services/
│           └── recommender.py # Gemini Studio integration & cold-start fallback engine
│
└── frontend/
    ├── Dockerfile            # Multi-stage production container (Node build -> Nginx)
    ├── nginx.conf            # Nginx SPA router & backend reverse proxy
    ├── package.json          # Node dependencies (React 18, Vite, Lucide, Tailwind)
    ├── tailwind.config.js    # Tailwind theme & design tokens
    ├── vite.config.ts        # Vite build & local dev proxy configuration
    ├── index.html            # HTML template with Inter typography
    └── src/
        ├── App.tsx           # Master application coordinator
        ├── index.css         # Tailwind directives & custom scrollbars
        ├── types/
        │   └── index.ts      # Shared TypeScript data interfaces
        ├── services/
        │   └── api.ts        # Type-safe API client with session management
        └── components/
            ├── Navbar.tsx    # Header with search, liked counter, and session badge
            ├── ProductCard.tsx # Product card with like toggle & 1-5 star ratings
            ├── ProductGrid.tsx # Catalog grid with category pills, sorting, and pagination
            ├── RecommendationsSection.tsx # AI suggestions bar with async skeletons & badges
            └── SessionDrawer.tsx # Slide-over panel to view, switch, and reset sessions
```

---

## 4. Quickstart Guide

### Option A: Running with Docker Compose (Recommended)

1. **Clone & Enter the Repository**:
   ```bash
   cd e_commerce-project
   ```

2. **Configure Environment Variables**:
   Copy `.env.example` to `.env` and set your Google Gemini API Key:
   ```bash
   cp .env.example .env
   ```
   Edit `.env`:
   ```ini
   GEMINI_API_KEY=your_actual_gemini_api_key_here
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```
   *(Note: If you do not have a Gemini API key yet, you can leave it blank; the app will automatically use the built-in smart heuristic recommender!)*

3. **Start the Stack**:
   ```bash
   docker-compose up --build
   ```

4. **Access the Application**:
   - **Frontend Web UI**: `http://localhost:3000` (or `http://localhost:5173`)
   - **FastAPI Interactive Swagger Docs**: `http://localhost:8000/docs`
   - **Backend Health Check**: `http://localhost:8000/health`

---

### Option B: Running Locally without Docker (SQLite Fallback)

The backend is built with dual-engine support. If Docker is not available, it defaults seamlessly to `sqlite+aiosqlite:///./ecommerce.db`.

#### 1. Backend Setup:
```bash
cd backend
python -m pip install -r requirements.txt
python -m alembic upgrade head  # Runs database migrations
python -m app.seed              # Seeds 24 mock products
python -m uvicorn app.main:app --reload --port 8000
```

#### 2. Frontend Setup (in a separate terminal):
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## 5. Database Migrations (Alembic)

The database schema is managed using **Alembic**:
- **Automatic execution**: Migrations run automatically on container start (`alembic upgrade head`).
- **Create a new migration**: After modifying database models in `app/models.py`, generate a new migration:
  ```bash
  docker compose exec backend alembic revision --autogenerate -m "describe changes"
  ```
  Review the generated migration script in `backend/alembic/versions/` and rebuild.
- **Check migration status**:
  ```bash
  docker compose exec backend alembic current
  ```
- **First-time note**: If upgrading from a database volume created before Alembic was introduced, reset the volume once with:
  ```bash
  docker compose down -v
  ```

### Database Seeding & Product Synchronization
- **Startup Seeding**: By default, mock products are inserted only when the catalog is empty (`ON CONFLICT (id) DO NOTHING`). If products already exist, startup seeding is skipped.
- **Opt-in Catalog Sync (`SEED_SYNC_PRODUCTS`)**: Set `SEED_SYNC_PRODUCTS=true` in `.env` or Docker environment to upsert all product details from `mock_products.json` without wiping interactions.
- **Force Re-seeding (`--force`)**:
  ```bash
  docker compose exec backend python -m app.seed --force
  ```
  > ⚠️ **WARNING**: Force re-seeding deletes all existing products from the database, which **wipes all user interactions and likes** via database `ON DELETE CASCADE`.

### Synthetic Demo Users (Personas)
Collaborative filtering ("users who liked X also liked Y") requires real historical co-engagement data across multiple users. To provide realistic co-like patterns out of the box without requiring manual manual interaction setup, the database seeds **18 synthetic user sessions** based on **6 deterministic personas** (`backend/app/synthetic_personas.json`):
1. **Audiophile / Tech** (`audiophile`, 3 users): High affinity for Electronics (`audio`, `wireless`, `music`) with secondary Fitness/Outdoor cross-likes.
2. **Home Cook & Culinary** (`home_cook`, 3 users): High affinity for Home & Living (`kitchen`, `cooking`, `cookware`, `coffee`) with secondary Beauty/Wellness cross-likes.
3. **Fitness & Outdoors Athlete** (`fitness`, 3 users): High affinity for Fitness & Outdoors (`fitness`, `workout`, `gym`, `outdoor`) with secondary Electronics cross-likes.
4. **Fashion & Lifestyle** (`fashion`, 3 users): High affinity for Fashion (`apparel`, `fashion`, `casual`, `leather`) with secondary Beauty/Wellness cross-likes.
5. **Beauty & Wellness Enthusiast** (`wellness`, 3 users): High affinity for Beauty & Wellness (`skincare`, `wellness`, `aromatherapy`, `relaxation`) with secondary Home & Living cross-likes.
6. **Remote Worker / WFH** (`remote_worker`, 3 users): High affinity for Electronics (`productivity`, `office`, `desk-setup`, `ergonomic`) with secondary Home & Living cross-likes.

**Characteristics & Rules:**
- **Deterministic & Idempotent**: Session UUIDs are generated from a constant namespace (`uuid.uuid5`), and seeding uses `ON CONFLICT DO NOTHING`. Running the seeder multiple times adds 0 records and leaves existing data intact.
- **Flag Control (`SEED_SYNTHETIC_USERS`)**: Enabled by default (`SEED_SYNTHETIC_USERS=true`). Set to `false` in `.env` to disable synthetic user generation.
- **CLI Seeding**:
  ```bash
  docker compose exec backend python -m app.seed --synthetic-only
  ```
- **Session Protection (`is_synthetic`)**: Synthetic sessions have `is_synthetic=True` in the database. Resetting a synthetic demo session via `/api/user/session/reset` is blocked with **HTTP 403 Forbidden** to protect baseline co-engagement patterns.

---

## 6. API Reference Table

All endpoints are prefixed with `/api`. Interactive documentation and testing are available at `/docs`.

| Method | Endpoint | Description | Query / Body Parameters | Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | System & Gemini engine health | None | `{ "status": "healthy", "gemini_configured": true }` |
| `GET` | `/api/products` | Paginated catalog with like state | `category`, `search`, `sort_by`, `page`, `page_size`, `session_id` | `PaginatedProductsResponse` |
| `GET` | `/api/products/categories`| List all unique categories | None | `["Beauty & Wellness", "Electronics", ...]` |
| `GET` | `/api/products/{id}` | Single product details | `session_id` | `ProductOut` |
| `GET` | `/api/products/{id}/also-liked` | Frequently co-liked products ("Users who liked this also liked") | `limit=4` (1-12), `session_id` | `AlsoLikedResponse` |
| `POST`| `/api/products/like` | Like or unlike a product in session (rating field deprecated) | `{ "session_id": "uuid", "product_id": 1, "is_liked": true }` | `InteractionOut` |
| `POST`| `/api/products/rate` | Rate 1-5 stars or clear rating (`score: null`) | `{ "session_id": "uuid", "product_id": 1, "score": 4 }` | `InteractionOut` |
| `GET` | `/api/recommendations` | Fetch AI recommendations | `session_id`, `limit=4` | `RecommendationResponse` |
| `POST`| `/api/recommendations` | Recommendations (stateless or session-based) | `{"product_ids": [1, 3, 7]}` and/or `{"session_id": "uuid"}`, `limit=4` (1-10) | `RecommendationResponse` |
| `POST`| `/api/user/session` | Create new session or resume existing | `{ "session_id": "uuid", "display_name": "..." }`, `X-Client-ID` | `SessionOut` |
| `GET` | `/api/user/session` | Inspect current session (read-only, 404 if unknown) | `session_id` | `SessionOut` |
| `GET` | `/api/user/session/history` | Paginated recommendation history log | `session_id`, `page=1`, `page_size=10` (max 50) | `SessionHistoryResponse` |
| `GET` | `/api/user/sessions` | List all sessions for calling browser client | Header: `X-Client-ID` (required) | `List[ClientSessionItem]` |
| `POST`| `/api/user/session/reset`| Reset all likes, ratings, and AI history for a session | `session_id` | `SessionOut` |

### Session Management & Recommendation History Model
- **Anonymous Session & Client Architecture**: The application operates without requiring traditional user authentication. Each browser instance generates and persists an anonymous client UUID (`novacommerce_client_id`) in `localStorage` and sends it via the `X-Client-ID` header. Active user sessions are tracked via UUID (`gemini_ecommerce_session_id`).
- **Session Resumption & Labeling**: `POST /api/user/session` allows creating fresh sessions, binding sessions to the browser client, and assigning human-readable `display_name` labels (e.g. *"Gaming Desk Setup"* or *"Home Barista"*).
- **Read-Only Session Inspection**: `GET /api/user/session` strictly retrieves session state and returns HTTP 404 if the session ID does not exist in PostgreSQL.
- **Recommendation History Logging**: Every successful recommendation run (both session-based and stateless) is saved to the `recommendation_logs` table with metadata (model, latency, source, input product IDs, and generated recommendations with their AI reasons). Users can review their past recommendation runs directly in the Session Manager drawer.
- **Synthetic Demo Session Protection**: Seeded persona sessions have `is_synthetic=True`. Writes (`/products/like`, `/products/rate`), resets, and resume operations targeting synthetic sessions are rejected with **HTTP 403 Forbidden** to protect baseline collaborative co-engagement patterns.

### Stateless Recommendations Example (Brief's Contract)
The recommendation engine accepts stateless payloads specifying explicit liked product IDs (`product_ids: [1, 3, 7]`) without requiring an active browser session:

```bash
curl -X POST http://localhost:8000/api/recommendations \
  -H "Content-Type: application/json" \
  -d '{"product_ids": [1, 3, 7], "limit": 3}'
```

Sample JSON response:
```json
{
  "session_id": null,
  "recommendations": [
    {
      "id": 2,
      "title": "Apex Pulse Smartwatch Pro",
      "category": "Electronics",
      "price": 249.5,
      "image_url": "/products/product-2.svg",
      "rating": 4.8,
      "reason": "Users who liked AuraSound ANC Wireless Headphones also liked this",
      "confidence": 0.92,
      "also_liked_by": 10,
      "because_you_liked": [1],
      "candidate_source": "collaborative"
    }
  ],
  "based_on_product_ids": [1, 3, 7],
  "source": "fallback_heuristic",
  "status": "success"
}
```

### Interaction Signal Classification
Likes and ratings are treated as independent behavioral signals:
- **Positive Signals**: Products where `is_liked == True` OR user `rating >= 4`. These constitute the ingested user taste profile and `based_on_product_ids`.
- **Negative Signals**: Products where user `rating <= 2` AND `is_liked == False`. These products are strictly excluded from candidates, penalised in heuristic fallback scoring (-2.0 category, -1.0 per tag), and passed to the Gemini prompt under a dedicated "Disliked products (AVOID recommending similar items)" block.
- **Neutral Signals**: Products with `rating == 3` without a like are ignored as neutral feedback.
- **Table Hygiene**: If a product has `is_liked == False` and its rating is cleared (`score: null`), its interaction record is automatically deleted from the database.

---

## 7. AI Recommendation Engine & Candidate Pipeline

### Hybrid Candidate Generation Architecture
Recommendations follow a multi-stage hybrid retrieval and re-ranking pipeline combining collaborative co-engagement intelligence with content-based matching:

```mermaid
graph TD
    UserLikes[User Ingested Positive Profile<br/>Likes & Ratings >= 4] --> CollabEngine[Collaborative Engine<br/>Co-Likes across Peer Sessions]
    UserLikes --> ContentEngine[Content Engine<br/>Category Match & Tag Overlap]
    CollabEngine -->|Up to 15 Candidates| Pool[Bounded Candidate Pool<br/>Max 20 Items Total]
    ContentEngine -->|Fills Remaining Slots| Pool
    Pool --> GeminiRanker[Gemini Studio Re-Ranker<br/>Model: gemini-3.5-flash-lite]
    GeminiRanker -->|Strict Schema Validation| Validated[Personalized Recommendations<br/>1-Sentence Badges & Co-Like Evidence]
    Pool -.->|Offline / No API Key| HeuristicFallback[Heuristic Fallback Engine<br/>Co-Like Boost +1.5*min(N,4)]
    HeuristicFallback --> Validated
```

### Pipeline Execution Stages
1. **Collaborative Co-Like Retrieval**: Peer sessions sharing positive interactions with the user's positive items are queried. Co-liked products are ranked by `also_liked_by` (distinct peer count) and mapped to `because_you_liked` seed items (up to 15 items).
2. **Content-Based Slot Filling**: If collaborative items are fewer than 20, the candidate pool is filled with products sharing categories and tags with the user's taste profile, ranked by catalog popularity and rating.
3. **Grounded LLM Reasoning**: The 20 bounded candidates are formatted with their `also_liked_by` metrics and `because_you_liked` seed titles. Gemini re-ranks candidates and generates concise, explainable reasoning badges (e.g. *"Shoppers who liked AuraSound ANC Wireless Headphones also liked this..."*).
4. **Zero-Hallucination Guardrails**: Model responses are strictly parsed via Pydantic (`GeminiRecList`). Every suggested ID must exist in the candidate map; fabricated or unlisted IDs are discarded.
5. **Deterministic Heuristic Fallback**: If no Gemini API key is configured or an external network error occurs, the system scores candidates deterministically (`Co-like Boost +1.5*min(also_liked_by, 4)` + `Category Match +3.0` + `Tag Overlap +1.5/tag` - `Dislike Penalties`), ensuring 100% uptime.

### Gemini Quota Protection & Engine Reliability
To ensure the application remains responsive, cost-efficient, and resilient against API rate limits:
- **Client-Side Debounce (1500 ms)**: Rapid consecutive likes or star ratings update session state immediately while batching recommendation refresh requests using a debounced timer. Stale responses are discarded via monotonic request IDs.
- **In-Memory TTL Cache (`RECOMMENDATION_CACHE_TTL_SECONDS=600`, max 500 entries)**: Recommendation results generated by Gemini are cached based on a SHA-256 hash of model, limit, sorted positive IDs, sorted negative IDs, and session identifier. Cache hits return `cached: true` with sub-millisecond latency and bypass writing redundant telemetry rows.
- **Single-Flight Request Deduplication**: Concurrent identical recommendation requests share an `asyncio.Lock` per cache key, executing only one LLM call while other callers wait and read the cached response.
- **Force Refresh (`refresh=true`)**: Users can bypass the cache at any time via the UI Refresh button or by supplying `?refresh=true` (GET) or `{"refresh": true}` (POST).
- **HTTP 429 Cooldown Circuit Breaker (`GEMINI_COOLDOWN_SECONDS=60`)**: If Gemini responds with HTTP 429 (`RESOURCE_EXHAUSTED`), the backend enters a 60-second cooldown period, immediately routing subsequent queries to the heuristic engine with telemetry status `fallback_rate_limited` without making redundant API calls.
- **Heuristic Top-Up**: If Gemini returns fewer valid catalog IDs than requested, the remaining slots are topped up from the heuristic ranking (`ranked_by: 'gemini' | 'heuristic'`), preserving high quality recommendations.
- **AI Debug Toggle (`DEBUG_AI=false`)**: By default, raw prompts and unparsed model outputs are redacted from API responses and AI Inspector for security and payload compactness. Set `DEBUG_AI=true` to inspect raw traces.

---

## 8. Automated Verification & Testing

### One-Command Disposable Test Suite (PostgreSQL + Mocked Gemini)

Execute the full backend test suite in a single command against an isolated, throwaway PostgreSQL container with strict Gemini API mocking and code coverage:

```bash
docker compose -f docker-compose.test.yml up --build --abort-on-container-exit --exit-code-from tests
docker compose -f docker-compose.test.yml down -v
```

**What this command does**:
1. **Throwaway In-Memory Database**: Spawns a dedicated PostgreSQL 16 container (`db_test`) backed by an in-memory `tmpfs` volume (`/var/lib/postgresql/data`) without publishing host ports, ensuring zero host state pollution and high-speed I/O.
2. **Healthcheck Synchronization**: Waits for PostgreSQL to be completely ready via native `pg_isready` healthcheck before launching test execution.
3. **Automated Migration & Coverage**: Builds the multi-stage `test` target from `backend/Dockerfile` with `requirements-dev.txt`, runs all pending migrations (`alembic upgrade head`), and executes pytest with terminal coverage reporting (`--cov=app --cov-report=term-missing`).
4. **Strict Gemini Mocking & Isolation**: Sets `GEMINI_API_KEY=""` and enforces an autouse test fixture that automatically fails any test attempting to instantiate a real `google.genai.Client`.
5. **Clean Tear-Down**: `docker compose -f docker-compose.test.yml down -v` cleanly removes the disposable containers and volumes.

### Quick Local Run (SQLite)

For rapid developer iteration without Docker:

```bash
cd backend
pytest -q --cov=app --cov-report=term-missing
```

**Test Suite Coverage Areas** (19 Integration & Unit Tests):
- **Area 1: Products & Database Migrations**: Alembic migration head validation (`alembic_version` contains `0004`), category taxonomy, product pagination, search filters, seed idempotency, and PostgreSQL sequence synchronization.
- **Area 2: Likes & Ratings Interactions**: Disentangled like flag vs 1-5 star ratings, unlike state preservation, atomic interaction upserting, and validation bounds.
- **Area 3: Sessions & History Management**: Session creation, display name updates, client-scoped session listing (`X-Client-ID`), history pagination/ordering, and synthetic demo session immutability.
- **Area 4: Recommendations Engine**: Stateless recommendations (`product_ids` payload), grounding candidate deduplication, candidate bounds, and API key redaction in error traces.
- **Area 5: Collaborative Filtering & Personas**: Seeded synthetic user personas, co-like clusters, and the collaborative `/api/products/{id}/also-liked` endpoint.
- **Area 6: Cache, Quota Protection & Cooldown**: In-memory TTL cache hits, single-flight lock deduplication, cache bypass (`refresh=true`), heuristic candidate top-up, and HTTP 429 rate limit circuit breaking.
- **Area 7: Error Handling & Hygiene**: Global unhandled exception handler returning sanitized HTTP 500 JSON without leaking tracebacks or secrets, and eager loading of interaction products eliminating N+1 queries.

---

## 9. Known Limitations & Future Roadmap

1. **In-Memory Process Cache**: The recommendation cache operates in-memory per backend process (`TTLCache`). It resets on container restart and is not shared across multi-process workers. A production deployment with horizontal scaling would use Redis for distributed caching.
2. **Candidate Pool Bounding**: For low-latency responses with Gemini Flash (~1.2s), the candidate pool is bounded to the top 20 candidate items. In a catalog with 100,000+ items, a vector database (such as pgvector or ChromaDB) would serve as a pre-filtering ANN layer before LLM re-ranking.
3. **Multi-Item Carts & Purchases**: Currently focused on Likes and 1-5 Star Ratings as interaction signals. Future versions can incorporate "Add to Cart" and "Purchased" signals into user profiles.
4. **Session Expiry**: Sessions are persistent indefinitely in the database; in enterprise production, a background cron job could archive sessions older than 90 days.
5. **Synthetic Baseline Data**: Collaborative recommendations are partly based on seeded synthetic user persona behaviour to establish initial co-engagement density.
6. **Session Security**: As the application uses an anonymous, passwordless session model, anyone possessing a session UUID can view or resume that session. Production deployments requiring multi-tenant privacy should layer OAuth2/JWT authentication.
7. **Client Storage Dependency**: A browser's active session list is linked to its client UUID stored in `localStorage`. Clearing browser cache/storage resets the local client UUID and its associated session list (though individual sessions remain stored in PostgreSQL).

---

## 10. License

This project is licensed under the MIT License.
