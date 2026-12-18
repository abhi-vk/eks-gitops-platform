# EKS GitOps Platform: Incident Tracker

A production-style platform on AWS EKS. Terraform builds the infrastructure, GitHub Actions builds and scans the image, Argo CD deploys it (GitOps), and Prometheus with Alertmanager watches it and alerts to Slack.

The workload is **Incident Tracker**, a small app where an operations team logs platform failures (pod crashes, failed jobs, bad deploys, broken pipelines) with a timeline, root cause and file attachments.

➡️ **Full design: [docs/architecture.md](docs/architecture.md)**

## The application

| Part | Technology | Locally | On AWS |
|---|---|---|---|
| API + web UI | Python Flask, served by gunicorn | container | pods on EKS |
| Records | PostgreSQL via SQLAlchemy, schema by Alembic migrations | Postgres container | RDS |
| Attachments | S3 via boto3 | SeaweedFS container (S3 API) | S3 bucket, accessed through IRSA |
| Metrics | Prometheus client, `/metrics` | – | scraped by Prometheus |

All configuration comes from environment variables, so **the same image runs in every environment**.

### Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness probe: process alive (no dependency checks) |
| GET | `/ready` | Readiness probe: database reachable |
| GET | `/metrics` | Prometheus metrics |
| GET / POST | `/api/v1/incidents` | List (filter by status, severity, environment, service) / create |
| GET / PATCH | `/api/v1/incidents/<id>` | Details with timeline and attachments / change status, severity, root cause |
| POST | `/api/v1/incidents/<id>/updates` | Add a timeline note |
| POST | `/api/v1/incidents/<id>/attachments` | Upload a file (multipart field `file`, max 5 MB) |
| GET | `/api/v1/attachments/<id>` | Download a file |

Rules: an incident can only be **resolved with a root cause**, and every status or severity change is written to the timeline automatically.

## Run locally (Docker)

```powershell
docker compose up --build
```

Then load demo data once, from a second terminal:

```powershell
docker compose exec app python -m app.seed
```

- App: http://localhost:8000
- Uploaded files (SeaweedFS file browser): http://localhost:8888/buckets/

Stop with `docker compose down`. Add `-v` to also delete the database and file volumes.

## Run the tests

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest
```

The tests need no Docker and no AWS account: they use in-memory SQLite and a fake S3 (moto).

## Image optimisation

`Dockerfile.baseline` is a typical first Dockerfile (full `python:3.12`, single stage, root user, Flask dev server), kept only to measure against. `Dockerfile` is the one that ships.

| | Baseline | Optimised | Change |
|---|---|---|---|
| Base image | `python:3.12` | `python:3.12-slim`, multi-stage | |
| Runs as | root | non-root `appuser` (UID 10001) | |
| Server | Flask dev server | gunicorn | |
| Size on disk | 1.83 GB | 310 MB | **−83%** |
| Compressed size (what a node pulls) | 488 MB | 78.8 MB | **−84%** |
| HIGH + CRITICAL findings | 565 (5 critical) | 62 (0 critical) | **−89%, critical 5 → 0** |
| Unique CVE IDs (HIGH + CRITICAL) | 315 | 19 | **−94%** |

Measured on 18 Dec 2026 with Docker 29.8.0 and Trivy 0.77.0 (vulnerability DB of the same day). Both images are Debian 13.8, and every finding is in OS packages from the base image, none in the Python packages. Most of the reduction comes from the slim base image: our dependencies ship as prebuilt wheels, so the multi-stage build saves little on its own. CVE counts change as new vulnerabilities are published, so a rescan on another day will differ.

Reproduce:

```powershell
docker build -f Dockerfile.baseline -t incident-tracker:baseline .
docker build -t incident-tracker:optimized .
docker images incident-tracker
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 image --scanners vuln --severity HIGH,CRITICAL incident-tracker:optimized
```

## Roadmap

| Stage | What | Status |
|---|---|---|
| 1 | App + production container (multi-stage, non-root, gunicorn: 83% smaller, critical CVEs 5 → 0), docker-compose, tests | ✅ |
| 2 | Terraform: VPC, EKS, ECR, RDS, S3, with separate `dev` and `prod` state | ⏳ |
| 3 | Helm chart: probes, resources, HPA, migration Job, ingress via AWS Load Balancer Controller | ⏳ |
| 4 | CI with GitHub Actions: test → build → Trivy scan → push to ECR (OIDC, no AWS keys) | ⏳ |
| 5 | CD with Argo CD: dev syncs automatically, prod after an approved PR | ⏳ |
| 6 | IRSA + External Secrets (Secrets Manager) | ⏳ |
| 7 | Monitoring: Prometheus, Grafana, Alertmanager → Slack | ⏳ |

## Repository layout

```
app/                Flask application (API, models, storage, metrics, UI)
migrations/         Alembic database migrations
tests/              pytest suite
docs/               architecture and runbooks
infra/              Terraform: modules/ and envs/{shared,dev,prod}      (stage 2)
charts/             Helm chart for the app                               (stage 3)
.github/workflows/  CI pipeline                                          (stage 4)
gitops/             Argo CD Applications and per-environment values      (stage 5)
monitoring/         Prometheus alert rules, Alertmanager/Slack config    (stage 7)
```
