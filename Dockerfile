FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ALLOY_DATABASE_PATH=/app/data/alloy.sqlite3

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . \
    && groupadd --system alloy \
    && useradd --system --gid alloy --home-dir /app alloy \
    && mkdir -p /app/data \
    && chown alloy:alloy /app/data

USER alloy
VOLUME ["/app/data"]
CMD ["python", "-m", "alloy"]
