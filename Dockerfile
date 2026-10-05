FROM python:3.12-slim

WORKDIR /app
COPY config /app/config
COPY server /app/server
WORKDIR /app/server
RUN pip install --no-cache-dir .

ENV JERRY_DATABASE_URL=sqlite:////data/jerry.db
ENV JERRY_RELAY_DIR=/data/relay
EXPOSE 8787

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8787"]
