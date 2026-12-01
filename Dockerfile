FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml LICENSE ./
COPY requirements ./requirements
RUN pip install --upgrade pip && pip install -r requirements/ml.txt

COPY src ./src
COPY dashboard ./dashboard
COPY experiments ./experiments
COPY alembic.ini ./

RUN pip install --no-deps --no-build-isolation -e .

EXPOSE 8000 8501

CMD ["uvicorn", "aegisnet.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
