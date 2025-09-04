FROM python:3.13-alpine

WORKDIR /app
ENV PYTHONUNBUFFERED=1

RUN apk add --no-cache \
    build-base \
    postgresql-dev \
    gcc \
    musl-dev \
    && pip install poetry

COPY ../pyproject.toml ../poetry.lock* ./

RUN poetry config virtualenvs.create false && \
    poetry install --no-root --no-interaction --no-ansi

RUN mkdir api

COPY api/ ./api/

CMD ["poetry", "run", "uvicorn", "api.main:socket_app", "--host", "0.0.0.0", "--port", "8000"]
