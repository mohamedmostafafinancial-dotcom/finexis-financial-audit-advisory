FROM python:3.10-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    FINEXIS_ENV=production FINEXIS_HOST=0.0.0.0 FINEXIS_PORT=8080 FINEXIS_DATA_DIR=/app/data
# postgresql-client provides pg_dump/pg_restore for the PostgreSQL backup adapter. Its major version must match the
# server (compose pins postgres:16; Debian bookworm's client is 15, so the PGDG client 16 is installed).
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl gnupg \
    && install -d /usr/share/postgresql-common/pgdg \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
    && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt bookworm-pgdg main" > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update && apt-get install -y --no-install-recommends postgresql-client-16 chromium fonts-noto-core fonts-noto-naskh-arabic tesseract-ocr \
    && apt-get purge -y gnupg && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*
RUN groupadd -r finexis && useradd -r -g finexis -d /app -s /usr/sbin/nologin finexis
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY --chown=finexis:finexis . .
RUN mkdir -p /app/data && chown -R finexis:finexis /app/data
USER finexis
VOLUME ["/app/data"]
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/api/health/ready', timeout=4).status==200 else 1)"
CMD ["python", "-m", "finexis.app"]
