# ---- Stage 1: build ----
# Install dependencies into a separate folder, so the final image only gets
# the installed packages and none of pip's caches or build tools.
FROM python:3.12-slim AS build

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# ---- Stage 2: runtime ----
FROM python:3.12-slim

# Don't write .pyc files, and send logs straight to stdout (kubectl logs reads them).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Run as a normal user, not root: if the app is compromised, the attacker
# doesn't get root inside the container. Security scans flag root containers.
RUN useradd --create-home --uid 10001 appuser

WORKDIR /srv
COPY --from=build /install /usr/local
COPY app ./app
# Migrations ship in the same image, so the migration Job runs exactly the
# schema that matches this app version: `alembic upgrade head`.
COPY alembic.ini ./
COPY migrations ./migrations

USER appuser
EXPOSE 8000

# gunicorn is a production server. Flask's built-in server is for development only.
# Bind 0.0.0.0 so traffic from outside the container (the k8s Service) can reach it.
# 1 worker + 4 threads: one process keeps Prometheus metrics in one place.
# To handle more load, Kubernetes adds pods (HPA), not gunicorn workers.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", "--access-logfile", "-", "app.main:app"]
