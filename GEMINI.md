# Project context for Gemini CLI

## Project
E-commerce Product Recommender (NovaCommerce). Brief: "E-commerce Product Recommender v1.0.pdf".
Stack (fixed, do not change): FastAPI (Python 3.12, async SQLAlchemy 2.0, Pydantic v2) · React 19 + Vite + TypeScript + Tailwind · PostgreSQL 16 · Google Gemini (google-genai SDK) · Docker Compose.

## Functional requirements (must always keep working)
1. Display mock products (paginated, filter, search).
2. Users like and/or rate (1-5) products.
3. Gemini recommendations ("users who liked X also liked...") grounded ONLY in catalog products.
4. User sessions saved in PostgreSQL and viewable.

## Rules for every change
- Only touch the files needed for the current task. Do not refactor unrelated code.
- Show me a short plan (files + changes) BEFORE editing, then wait for my confirmation.
- Never put secrets in code, logs, URLs or the frontend. GEMINI_API_KEY lives only in .env (backend).
- Keep existing API routes working unless the task explicitly says to change them.
- PostgreSQL is the target database. SQLite is only for local dev; code must work on both.
- After editing, list every file changed and explain how to verify the change.
- Do not disable TLS/SSL verification anywhere.
- NEVER read, create, modify, rename or delete any `.env` file (root or backend/). Only `.env.example` may be edited.
- Never print, log or echo environment variable values.
- Never change the corporate CA block in the Dockerfiles: backend uses `COPY certs/ /usr/local/share/ca-certificates/corp/` + `update-ca-certificates`; frontend uses `NODE_EXTRA_CA_CERTS` from `frontend/certs/`. Do not rename or move the `certs/` folders.
- Never change POSTGRES_USER, POSTGRES_PASSWORD or POSTGRES_DB defaults in any docker-compose file. `.env.example` keeps `POSTGRES_USER=postgres` and `POSTGRES_DB=ecommerce` as placeholders.
- The backend service in docker-compose.yml must always build `target: runtime`. Never reorder the Dockerfile stages.

