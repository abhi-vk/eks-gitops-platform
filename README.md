# DevOps Journey

A practical learning hub for understanding how code moves from development to production. Explore concise explanations of DevOps tools and practices, with hands-on starting points and links to official resources. The site is served by a small Flask application with sample API routes.

## Topics

Git, CI/CD, GitHub Actions, Docker, Kubernetes, Terraform, Helm, Argo CD, ingress, DNS, observability, security, and end-to-end delivery.

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python app\main.py
```

Run `python app\main.py` from the project folder whenever you want to start the app. Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser. Search and filter learning modules, or mark topics complete to track progress in your browser. The interactive Flask development server stops with `Ctrl+C`.

## Test

```powershell
python -m pytest
```

## Run in a container

```powershell
docker build -t devops-hub:local .
docker run --rm -p 8000:8000 devops-hub:local
```

The image uses a multi-stage build, runs as a non-root user and serves the app with gunicorn.

## Roadmap: production platform on AWS EKS (in progress)

This app is the workload for a production-style platform. It's being built in stages:

| Stage | What | Status |
|---|---|---|
| 1 | Production container (multi-stage, non-root, gunicorn) | ✅ |
| 2 | Terraform: VPC, EKS, ECR, RDS, with separate `dev` and `prod` state | ⏳ |
| 3 | Kubernetes with Helm: probes, resource limits, HPA, ingress via the AWS Load Balancer Controller | ⏳ |
| 4 | CI with GitHub Actions: test → build → Trivy scan → push to ECR | ⏳ |
| 5 | CD with Argo CD (GitOps): dev syncs automatically, prod after an approved PR | ⏳ |
| 6 | Secrets (Secrets Manager + External Secrets, IRSA) and monitoring | ⏳ |

Planned layout:

```
app/            Flask application
tests/          pytest suite
infra/          Terraform modules and envs/{dev,prod}
charts/         Helm chart for the app
gitops/         Argo CD applications per environment
.github/        CI workflows
```
