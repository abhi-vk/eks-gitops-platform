# Architecture

This document explains how the platform is built, how a request and a deploy move through it, how dev and prod are separated, and how failures are detected and alerted to Slack. Each section says **what problem a piece solves and what breaks without it**.

Status: the application (stage 1), the Terraform infrastructure (stage 2) and the Helm chart (stage 3, tested on a local kind cluster) are built. Stages 4–7 follow this design.

---

## 1. The big picture

```mermaid
flowchart LR
    dev[Developer] -->|git push / PR| gh[GitHub repo]
    gh --> ci[GitHub Actions<br/>test · build · Trivy scan]
    ci -->|push image| ecr[(Amazon ECR)]
    ci -->|bump image tag| gitops[gitops/ values in Git]
    gitops -->|watches| argo[Argo CD<br/>in EKS]
    argo -->|deploys| app[Incident Tracker pods]

    user[User] --> alb[Application Load Balancer]
    alb --> app
    app --> rds[(RDS PostgreSQL)]
    app --> s3[(S3 attachments)]

    prom[Prometheus] -->|scrapes /metrics| app
    prom --> am[Alertmanager]
    am -->|alerts| slack[Slack channel]
```

Everything runs in **one AWS region: ap-southeast-2 (Sydney)**. The account can't use other regions, so high availability comes from **multiple availability zones (AZs)** inside that region.

---

## 2. AWS infrastructure (Terraform)

```mermaid
flowchart TB
    subgraph VPC["VPC 10.0.0.0/16 (ap-southeast-2)"]
        subgraph pub["Public subnets (AZ a, AZ b)"]
            alb[ALB]
            nat[NAT gateway]
        end
        subgraph priv["Private subnets (AZ a, AZ b)"]
            nodes[EKS worker nodes<br/>app pods, Argo CD, Prometheus]
        end
        subgraph data["Database subnets (AZ a, AZ b)"]
            rds[(RDS PostgreSQL)]
        end
    end
    internet((Internet)) --> alb --> nodes
    nodes --> nat --> internet
    nodes --> rds
    nodes -.-> s3[(S3)]
    nodes -.-> ecr[(ECR)]
    nodes -.-> sm[Secrets Manager]
```

| Piece | What it solves | Without it |
|---|---|---|
| **VPC with public and private subnets** | Only the load balancer faces the internet. Nodes and the database have no public IPs | Every pod and the DB would be directly attackable |
| **2 AZs** | If one data centre fails, the other keeps running | One AZ outage = full outage |
| **NAT gateway** | Private nodes can reach out (pull images, call AWS APIs) without being reachable from outside | Nodes need public IPs, or can't pull images at all |
| **EKS** | Managed Kubernetes control plane: AWS runs and patches the API server and etcd | We'd run and upgrade the control plane ourselves |
| **ECR** | Private image registry in the same region, with IAM access and image scanning | Public registry, rate limits, no IAM control |
| **RDS PostgreSQL** | Managed database: backups, patching, optional Multi-AZ failover | A database pod in the cluster, which we'd back up and recover by hand |
| **S3** | Cheap, durable file storage for attachments | Files on pod disks disappear when a pod restarts |
| **Security groups** | RDS accepts connections **only from the EKS nodes** on port 5432 | DB reachable from anything in the VPC |

**EKS setup:** Kubernetes 1.37, one managed node group of 2 × `c7i-flex.large` (2 vCPU, 4 GB, up to 29 pods each), one node per AZ. `t3.medium` was the first choice, but this account's AWS free plan only allows certain instance types and refused it.

**Cost control:** the AWS stack costs roughly $0.41/hour while running (EKS control plane $0.10, two nodes $0.22, NAT $0.06, RDS $0.03). It's created with `terraform apply` for a working session and removed with `terraform destroy` afterwards. An AWS Budgets email alert is set at $5. Day-to-day development happens locally (docker-compose, kind) for free.

---

## 3. Request flow: what happens when someone opens the app

```mermaid
sequenceDiagram
    participant U as User browser
    participant ALB as ALB (Ingress)
    participant SVC as K8s Service
    participant P as App pod
    participant DB as RDS
    participant S3 as S3
    U->>ALB: HTTPS request
    ALB->>SVC: forwards to a healthy target
    SVC->>P: picks a Ready pod
    P->>DB: SQL query (credentials from K8s Secret)
    P->>S3: file upload/download (IRSA credentials)
    P-->>U: JSON / page
```

1. **ALB**: the AWS Load Balancer Controller sees the Kubernetes `Ingress` and creates an ALB. It ends TLS and sends traffic straight to pod IPs.
2. **Service**: a stable address in front of pods that come and go.
3. **Readiness probe (`/ready`)**: a pod receives traffic only while it can reach the database. A pod that can't is taken out of rotation, not restarted.
4. **Database**: the connection string comes from a Kubernetes Secret, which **External Secrets** syncs from AWS Secrets Manager. Nothing secret lives in Git or in the image.
5. **S3**: the pod's ServiceAccount is linked to an IAM role (**IRSA**). boto3 gets short-lived credentials automatically, and the role may only read and write **its own bucket**.

---

## 4. Deploy flow: how a commit reaches prod (GitOps)

```mermaid
flowchart LR
    pr[PR merged to main] --> ci[CI: pytest]
    ci --> build[docker build<br/>tag = git SHA]
    build --> scan{Trivy scan<br/>HIGH/CRITICAL?}
    scan -->|found| fail[Pipeline fails<br/>nothing deployed]
    scan -->|clean| push[Push to ECR]
    push --> devtag[Commit new tag to<br/>gitops/dev values]
    devtag --> argodev[Argo CD syncs dev<br/>automatically]
    argodev --> check[Verify dev]
    check --> promote[PR: copy tag to<br/>gitops/prod values]
    promote --> approve[Review + approval]
    approve --> argoprod[Argo CD syncs prod]
```

| Step | Why |
|---|---|
| **Tag = git SHA**, never `latest` | You always know exactly which code is running, and a rollback is just the previous tag |
| **Trivy scan blocks the pipeline** | Known-vulnerable images never reach the registry |
| **CI logs in to AWS with OIDC** | GitHub gets short-lived AWS credentials per run. No AWS keys stored in GitHub secrets. The role trusts only this repo's `main` branch, matched on immutable owner/repo IDs (`repo:abhi-vk@97803980/eks-gitops-platform@1457752884:ref:refs/heads/main`), so PRs, other branches and a re-created repo with the same name can't assume it |
| **Build once, push the scanned image** | The `image` job hands its exact image to the `push` job as an artifact, so what Trivy scanned is what ships. `push` runs only on `main` and is the only job allowed an OIDC token |
| **CI doesn't touch the cluster** | CI only changes Git. Argo CD, inside the cluster, pulls changes. The cluster's credentials never leave it (pull model) |
| **Dev auto-syncs, prod needs a PR** | Fast feedback in dev, while every prod change is reviewed and recorded in Git |
| **Rollback = `git revert`** | Argo CD puts the cluster back to whatever Git says. Git history is the deploy history |
| **Migrations as a PreSync Job** | Argo CD runs `alembic upgrade head` as a Kubernetes Job **before** the new pods start. If the migration fails, the deploy stops and the old version keeps running |
| **Argo CD self-heal** | If someone changes the cluster by hand (`kubectl edit`), Argo CD reverts it to what Git says (no drift) |

---

## 5. Environments: dev vs prod

| | Local | dev | prod |
|---|---|---|---|
| Where | laptop: docker-compose / kind | EKS, namespace `dev` | EKS, namespace `prod` |
| Database | Postgres container | RDS database `incidents_dev` | RDS database `incidents_prod` |
| Files | SeaweedFS (S3 API) | S3 bucket `…-dev` | S3 bucket `…-prod` |
| IAM role (IRSA) | – | dev role → dev bucket only | prod role → prod bucket only |
| Deploys | manual | automatic on merge | PR + approval |
| Replicas | 1 | 1 | 2+, spread across AZs |
| Purpose | write code | practise, break things, test | stable, linked on the resume |

**Terraform state** is split so a mistake in dev can never touch prod:

```
infra/bootstrap     S3 bucket that holds the state files   (local state, built once)
infra/github-oidc   GitHub OIDC provider, CI push role     (own state file)    built once, never destroyed
infra/envs/shared   VPC, EKS cluster, ECR, RDS instance    (own state file)    built
infra/envs/dev      dev bucket, dev IAM role, dev secret   (own state file)    stage 6
infra/envs/prod     prod bucket, prod IAM role, prod secret (own state file)   stage 6
```

State lives in an S3 bucket (versioned, encrypted) with Terraform's native S3 lock file (`use_lockfile`), so two `terraform apply` runs can't corrupt it.

**Honest trade-off:** real companies usually give prod its own cluster or AWS account. This project shares one cluster with separate namespaces, databases, buckets and IAM roles, to keep the AWS bill small. The isolation is enforced by IAM and namespaces, and the design moves to separate clusters by adding one more `envs/` folder.

---

## 6. Security summary

| Control | Where |
|---|---|
| Non-root container, minimal multi-stage image | Dockerfile |
| Image scanning before push | Trivy in CI |
| No long-lived AWS keys anywhere | OIDC for CI, IRSA for pods |
| Secrets only in Secrets Manager, synced at runtime | External Secrets Operator |
| Least-privilege IAM: each environment's role reaches only its own bucket | Terraform IAM policies |
| Nodes and DB in private subnets; DB reachable only from nodes | VPC + security groups |
| Every change reviewed and recorded | Git + PRs + Argo CD |

---

## 7. Monitoring and alerting to Slack

```mermaid
flowchart LR
    app[App /metrics] --> prom[Prometheus]
    ksm[kube-state-metrics<br/>pod and job status] --> prom
    prom -->|alert rules| am[Alertmanager]
    am -->|webhook| slack[Slack #platform-alerts]
    prom --> graf[Grafana dashboards]
    sm[Secrets Manager<br/>Slack webhook URL] -.->|External Secrets| am
```

Installed with the **kube-prometheus-stack** Helm chart (Prometheus, Alertmanager, Grafana, kube-state-metrics). A `ServiceMonitor` tells Prometheus to scrape the app's `/metrics`.

### Alert rules

| Alert | Fires when | Severity |
|---|---|---|
| `IncidentTrackerDown` | no Ready app pods for 2 minutes | critical |
| `HighErrorRate` | more than 5% of requests return 5xx for 5 minutes | warning |
| `PodCrashLooping` | any pod in `CrashLoopBackOff` (kube-state-metrics) | warning |
| `CronJobFailed` | a Kubernetes Job finished with failures | warning |
| `P1IncidentLogged` | a P1 incident was created in the app (`incidents_created_total`) | critical |

### Slack setup

1. Create a Slack app with an **Incoming Webhook** for a channel such as `#platform-alerts`.
2. Store the webhook URL in **Secrets Manager**. It's a secret: anyone with it can post to the channel.
3. External Secrets syncs it into the cluster, and Alertmanager's config reads it from there.
4. Alertmanager **groups** related alerts into one message, waits before repeating, and sends a "resolved" message when the problem clears.

### Who watches the watcher?

- **Alerting never depends on the app.** If the Incident Tracker is down, Alertmanager still posts to Slack. The app is the **record** of incidents, not the alarm.
- A **single pod crash doesn't cause an outage**: prod runs 2+ replicas across AZs, the liveness probe restarts stuck pods, and the readiness probe keeps broken pods out of rotation.
- **Known limit:** Prometheus and Alertmanager run inside the same cluster. If the whole cluster goes down, nothing inside it can alert. The fix is an **external** check, for example a Route 53 health check or CloudWatch alarm on the ALB, sending to email through SNS. It's listed as a future improvement.

### Stretch goal

Alertmanager can also send every alert to the app, so a crash-looping pod **opens an incident automatically**. Slack stays the alarm; the app becomes the record.

The data model is ready (`source` = `manual` or `alertmanager`, and alert-created incidents can't be edited by hand), but the receiving endpoint is still to be built. Alertmanager posts its own fixed JSON (`status`, `alerts[]` with `labels`, `annotations`, `fingerprint`), which `POST /api/v1/incidents` can't accept, so stage 7 adds:

- `POST /api/v1/alerts/alertmanager`: translates each alert into an incident (alert name → title, labels → severity, environment, service), protected by a shared token.
- **Deduplication** by the alert's `fingerprint` (new column, migration 0003): a repeat of the same firing alert adds a timeline note instead of a new incident.
- **Resolved alerts** add a timeline note; the incident stays open until someone records the root cause.
- A second Alertmanager receiver (webhook) next to Slack.

---

## 8. Failure scenarios: what the platform does

| Failure | Detected by | What happens automatically | What a human does |
|---|---|---|---|
| One pod crashes | liveness probe | restarted; the other replica keeps serving | nothing, unless it loops |
| Pod crash-loops after a deploy | `PodCrashLooping` → Slack | old ReplicaSet pods keep serving (rolling update stops) | `git revert` the tag, Argo CD rolls back |
| Database unreachable | readiness probe, `IncidentTrackerDown` | pods leave rotation (no restart loop) | check RDS and security groups |
| Bad image with a critical CVE | Trivy in CI | pipeline fails, nothing pushed | bump the base image |
| Migration fails | Argo CD PreSync Job | deploy stops, old version stays | fix the migration, merge again |
| Someone edits prod by hand | Argo CD drift detection | self-heal reverts it | change it through Git instead |
| A whole AZ goes down | ALB health checks | traffic moves to pods in the other AZ | nothing (RDS Multi-AZ fails over if enabled) |
| Whole cluster down | not detected yet (see §7) | – | planned: external health check |

---

## 9. Application design (stage 1)

- **Stateless pods:** records in Postgres, files in S3, nothing stored on the pod. Any pod can serve any request, so scaling and restarts are safe.
- **12-factor config:** settings come from environment variables only (`DATABASE_URL`, `S3_BUCKET`, `S3_ENDPOINT_URL`, `APP_ENV`, `APP_VERSION`). The same image runs locally, in dev and in prod.
- **Liveness vs readiness:** `/health` checks nothing external, so a DB outage never triggers a restart loop. `/ready` checks the DB and controls traffic.
- **Migrations, not auto-create:** the schema is versioned with Alembic and applied once per deploy by a Job, never by each pod at startup (several pods would race).
- **Metrics labels use route patterns** (`/api/v1/incidents/<int:incident_id>`), not real URLs, to avoid a new time series per incident id.
- **gunicorn: 1 worker, 4 threads** per pod. Metrics stay in one process, and the platform scales by adding pods (HPA), not workers.
- **Files:** S3 key `incidents/<id>/<uuid>-<filename>`, so two uploads with the same name never overwrite each other. The download goes through the app, so the bucket stays private.
