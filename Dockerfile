FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless procps libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/__init__.py app/spark.py ./app/
COPY infra/ivysettings.xml ./infra/
ENV PYTHONPATH=/app PYSPARK_PYTHON=python3 HOME=/tmp
RUN python3 -c "from app.spark import session; spark = session('image-check'); assert spark.range(1).count() == 1; spark.stop()"
COPY . /app
ENTRYPOINT []
CMD ["python3", "-m", "app.pipeline", "--help"]

