# ---------- base: shared by test and runtime ----------
FROM python:3.12-slim AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Optional corporate root CA(s): put PEM *.crt files in backend/certs/ (builds fine with none)
COPY certs/ /usr/local/share/ca-certificates/corp/
RUN update-ca-certificates
ENV PIP_CERT=/etc/ssl/certs/ca-certificates.crt \
    REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

# curl is used by the docker-compose healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Non-root user (owns /app so pytest/coverage can write files)
RUN useradd --create-home --uid 1000 appuser && chown appuser:appuser /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ---------- test: used only by docker-compose.test.yml ----------
FROM base AS test
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY --chown=appuser:appuser app/ app/
COPY --chown=appuser:appuser alembic/ alembic/
COPY --chown=appuser:appuser alembic.ini pytest.ini .coveragerc ./
COPY --chown=appuser:appuser tests/ tests/
USER appuser
CMD ["sh", "-c", "alembic upgrade head && pytest -q --cov=app --cov-report=term-missing"]

# ---------- runtime: LAST stage, so `docker compose build` builds it by default ----------
FROM base AS runtime
COPY --chown=appuser:appuser app/ app/
COPY --chown=appuser:appuser alembic/ alembic/
COPY --chown=appuser:appuser alembic.ini ./
USER appuser
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
