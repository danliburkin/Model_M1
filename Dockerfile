FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
    requests \
    duckdb \
    python-dotenv \
    exchange_calendars \
    pandas \
    pytest

WORKDIR /app
COPY panel /app/panel
COPY scripts /app/scripts

CMD ["python", "-m", "panel.collect", "--universe", "a"]
