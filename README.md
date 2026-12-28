# EKS GitOps Platform: Incident Tracker

A production-style platform on AWS EKS, built end to end: **Terraform** creates the infrastructure, **GitHub Actions** tests, builds and scans the image, **Argo CD** deploys it from Git, and **Prometheus + Alertmanager** watch it and alert to Slack.

The workload is **Incident Tracker**, a small Flask app where an operations team logs platform failures (pod crashes, failed jobs, bad deploys) with a timeline, root cause and file attachments.

## Architecture

```
Developer ──PR──► GitHub ──► GitHub Actions: test · build · Trivy scan ──► Amazon ECR
                                   │ bumps image tag in gitops/
                                   ▼
                       Argo CD (in EKS) ──deploys──► Incident Tracker pods
                                                       │            │
User ──► ALB ──► pods (private subnets, 2 AZs)          ▼            ▼
                                              RDS PostgreSQL     S3 (attachments)
Prometheus ──scrapes /metrics──► Alertmanager ──► Slack
```

**AWS, ap-southeast-2 (Sydney):** VPC across 2 AZs (public / private / isolated database subnets, single NAT, S3 gateway endpoint) · EKS 1.37 with one managed node group (2 × c7i-flex.large, one per AZ) · ECR with immutable tags and scan on push · RDS PostgreSQL 16 reachable only from the EKS nodes, password generated into Secrets Manager.

The diagram shows the full design. The load balancer, S3 access and monitoring are not built yet (see [Status](#status)).

➡️ Full design and decisions: **[docs/architecture.md](docs/architecture.md)** · App details, API and image results: **[docs/application.md](docs/application.md)**

## Highlights

| | |
|---|---|
| Container image | multi-stage, non-root, gunicorn: **1.83 GB → 310 MB (−83%)**, critical CVEs **5 → 0** (Trivy) |
| Infrastructure | 62 AWS resources from Terraform; remote state in S3 with native locking; created and destroyed per session (~$0.41/hr while running) |
| Security | private nodes and database, no static AWS keys in CI (OIDC), nodes pull images with an IAM role, secrets never in Git |
| Config | 12-factor: the same image runs locally and on EKS; only environment variables change |
| GitOps | merge to running in dev: **6m31s**, hands-free · rollback with `git revert`: **2m22s** (both measured on kind) |

## Status

| Stage | What | Status |
|---|---|---|
| 1 | App, production container, docker-compose, tests | ✅ |
| 2 | Terraform: state bucket, VPC, EKS, ECR, RDS | ✅ |
| 3 | Helm chart: probes, resources, migration Job (tested on kind) | ✅ |
| 4 | CI: test → build → Trivy → push to ECR (OIDC) | ✅ |
| 5 | CD with Argo CD: dev auto-sync, self-heal, CI image-tag bump, prod released by PR; dev and prod run on EKS with RDS | ✅ |
| 6 | IRSA, External Secrets, per-environment S3 buckets, public access through an ALB | ⏳ |
| 7 | Monitoring: Prometheus, Grafana, Alertmanager → Slack | ⏳ |

## Running on EKS

First EKS run on 28 Dec 2026: Argo CD deployed the same image to dev (1 pod) and prod (2 pods, on nodes in different AZs), each with its own database on RDS. An incident created in dev does not appear in prod.

| dev | prod |
|---|---|
| ![Dev on EKS with one incident](docs/images/eks-dev.png) | ![Prod on EKS with no incidents](docs/images/eks-prod.png) |

The cluster is destroyed after each session to save cost, so there is no permanent live link. For now the app is reached with `kubectl port-forward`.

## Quick start

Run locally (Docker, no AWS needed):

```powershell
docker compose up --build
docker compose exec app python -m app.seed   # demo data, from a second terminal
```

App at http://localhost:8000. Tests (`python -m pytest`) and more in [docs/application.md](docs/application.md).

Build the AWS stack (Terraform ≥ 1.10, AWS CLI configured):

```powershell
cd infra/bootstrap;   terraform init; terraform apply   # once: state bucket
cd ../github-oidc;    terraform init; terraform apply   # once: GitHub OIDC provider + CI push role
cd ../envs/shared;    terraform init; terraform apply   # VPC, EKS, ECR, RDS (~20 min)
aws eks update-kubeconfig --region ap-southeast-2 --name eks-gitops
terraform destroy                                       # when done (also deletes the ECR repo and its images)
```

## Repository layout

```
app/, migrations/, tests/   Flask app, Alembic migrations, pytest suite
Dockerfile                  production image (Dockerfile.baseline: comparison only)
infra/bootstrap/            S3 bucket for Terraform state
infra/github-oidc/          GitHub OIDC provider + IAM role CI uses to push to ECR
infra/envs/shared/          VPC, EKS, ECR, RDS
docs/                       architecture and application details
charts/incident-tracker/    Helm chart: Deployment, Service, ConfigMap, migration Job
.github/workflows/          CI pipeline                    (stage 4)
gitops/                     Argo CD apps and env values    (stage 5)
```
