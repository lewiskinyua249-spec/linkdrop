FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    SHORTENER_DB=/data/linkdrop.sqlite3

WORKDIR /app

RUN groupadd --system --gid 10001 linkdrop \
    && useradd --system --uid 10001 --gid linkdrop --no-create-home linkdrop \
    && mkdir -p /data \
    && chown linkdrop:linkdrop /data

COPY server.py index.html styles.css app.js ./

USER 10001:10001

EXPOSE 8080

CMD ["python", "server.py"]
