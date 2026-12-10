FROM python:3.12-slim
ARG CUSTODIAN_VECTOR=0
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LANGGRAPH_STRICT_MSGPACK=true
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY backend/requirements.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/requirements.txt && useradd --create-home --uid 10001 custodian
RUN if [ "$CUSTODIAN_VECTOR" = "1" ]; then python -m pip install --no-cache-dir "psycopg[binary]==3.3.10"; fi
COPY backend/app /srv/backend/app
COPY knowledge_base /srv/knowledge_base
RUN mkdir /data && chown custodian:custodian /data
ENV CUSTODIAN_DB=/data/custodian.sqlite3 CUSTODIAN_ENGINE=langgraph
USER custodian
WORKDIR /srv/backend
EXPOSE 8000
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
