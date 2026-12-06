# rapidselector-configurator: the configuration's web page, API, checks and /metrics.
FROM python:3.11.18-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --require-hashes -r requirements.txt

COPY app ./app
COPY templates ./templates
COPY static ./static

# The database lives in the named volume at /data. Compose runs the container as the host user
# (rapidselector.sh sets the UID), so /data is writable for any user; a new volume copies this mode.
RUN mkdir /data && chmod 1777 /data

ARG RAPIDSELECTOR_COMMIT=unknown
ENV RAPIDSELECTOR_COMMIT=$RAPIDSELECTOR_COMMIT

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=6 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=5)"]
CMD ["python", "-m", "app"]
