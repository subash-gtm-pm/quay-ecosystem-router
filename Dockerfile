FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    QUAY_AS_OF=2026-12-02 \
    QUAY_SYNTHETIC_ONLY=true \
    DATABASE_URL=sqlite:////data/quay.db

RUN useradd --create-home --uid 10001 quay \
    && mkdir -p /data \
    && chown quay:quay /data

COPY pyproject.toml README.md alembic.ini ./
COPY quay ./quay
COPY alembic ./alembic
COPY slack ./slack
RUN pip install --no-cache-dir .

COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8741
ENTRYPOINT ["/entrypoint.sh"]
