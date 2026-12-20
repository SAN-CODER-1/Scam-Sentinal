FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Deterministic core needs nothing beyond the standard library.
# The [api] extra adds FastAPI, Pydantic and PyYAML.
COPY pyproject.toml ./
COPY app ./app
RUN pip install --upgrade pip && pip install ".[api]"

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
