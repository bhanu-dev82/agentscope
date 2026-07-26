FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY scripts ./scripts
COPY dashboards ./dashboards

ENV PYTHONUNBUFFERED=1
EXPOSE 8888

CMD ["python", "-m", "src.run"]
