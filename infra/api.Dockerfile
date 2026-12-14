FROM python:3.11-slim-bookworm
WORKDIR /app
COPY infra/api-requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY app/__init__.py app/config.py app/api.py app/ml_explain.py app/ml_diagnostics.py app/campaigns.py ./app/
COPY app/decision.py app/uplift.py app/domain.py app/generate.py ./app/
COPY app/realtime.py app/contract.py app/agent.py ./app/
COPY docs/catalog.json ./docs/catalog.json
ENV PYTHONPATH=/app
CMD ["python", "-m", "app.api"]

