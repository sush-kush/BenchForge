
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git less \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir pytest==8.4.1 pytest-json-ctrf==0.3.5

COPY click /app/click

RUN pip install --no-cache-dir -e /app/click

WORKDIR /app/click

ENV PYTHONPATH=/app/click/src
