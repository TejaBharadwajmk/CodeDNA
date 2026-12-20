# CodeDNA — Target AWS Production Architecture

**Target Scale:** Initial 100–150 active users / developer teams, with horizontal scale path to 1,000+ users without architectural rewrite.
**Design Principle:** Managed, boring, least-privilege AWS primitives. No Kubernetes, Kafka, or Redis until a verified bottleneck requires them.

---

## 1. Architecture Diagram

```mermaid
flowchart TB
    subgraph Internet["Public Internet (HTTPS / TLS 1.2+)"]
        DevUser["Admin / Developer Browser"]
        AgentClient["AI Agent (Python SDK / REST / MCP HTTP)"]
    end

    subgraph Edge["AWS Edge Layer"]
        R53["Route 53 DNS"]
        ACM["ACM TLS Certificates"]
        CF["CloudFront CDN (HTTPS)"]
        S3["S3 Bucket (Private OAC)\nReact + Vite Static Bundle"]
    end

    subgraph VPC["AWS VPC (2 Availability Zones)"]
        subgraph PublicSubnets["Public Subnets (AZ-a, AZ-b)"]
            ALB["Application Load Balancer\nHTTPS :443 -> HTTP :8000"]
            NAT["NAT Gateway\n(Optional: only if http_fetch enabled)"]
        end

        subgraph PrivateAppSubnets["Private App Subnets (AZ-a, AZ-b)"]
            ECS1["ECS Fargate Task 1\nFastAPI Gateway (non-root)"]
            ECS2["ECS Fargate Task 2\nFastAPI Gateway (non-root)"]
        end

        subgraph PrivateDBSubnets["Private DB Subnets (AZ-a, AZ-b)"]
            RDS[("Amazon RDS PostgreSQL\nEncrypted at rest, Automated Backups\nNo Public IP")]
        end
    end

    subgraph SecurityObs["AWS Security & Observability"]
        SM["AWS Secrets Manager\nDATABASE_URL, CODEDNA_ADMIN_KEYS"]
        IAM["IAM Task Execution & Task Roles\nLeast Privilege"]
        CW["CloudWatch Logs & Alarms\nStructured JSON Audit & App Logs"]
    end

    DevUser --> R53
    AgentClient --> R53
    R53 --> CF
    R53 --> ALB
    ACM -.-> CF
    ACM -.-> ALB
    CF --> S3

    ALB --> ECS1
    ALB --> ECS2
    ECS1 --> RDS
    ECS2 --> RDS

    ECS1 -.-> SM
    ECS2 -.-> SM
    IAM -.-> ECS1
    IAM -.-> ECS2
    ECS1 --> CW
    ECS2 --> CW
    ECS1 -.-> NAT
    ECS2 -.-> NAT
```

---

## 2. Component Responsibilities

| Component | Responsibility |
| --- | --- |
| **S3 + CloudFront** | Hosts compiled React + Vite static assets (`dist/`). S3 bucket has public access blocked and is served exclusively via CloudFront Origin Access Control (OAC) over HTTPS. |
| **Application Load Balancer (ALB)** | Terminates TLS (ACM certificate), forwards `https://api.<domain>` to ECS Fargate tasks on port `8000`, runs `/health` and `/ready` target health checks, and preserves client IP via `X-Forwarded-For`. |
| **ECS Fargate (FastAPI)** | Runs stateless, non-root Docker containers (`uvicorn app.main:app`). Minimum 2 tasks across 2 AZs for high availability and zero-downtime rolling deployments. |
| **RDS PostgreSQL** | Primary durable store for `tasks`, `notes`, `policies`, `approvals`, and hash-chained `audit_logs`. Placed in private DB subnets with `publicly_accessible = false`, KMS encryption, and 7+ day automated backups. |
| **AWS Secrets Manager** | Stores `DATABASE_URL` and `CODEDNA_ADMIN_KEYS` (supports multi-key rotation). Injected into ECS task environment at container startup via the ECS Task Execution Role. |
| **CloudWatch Logs** | Collects structured JSON stdout logs from Fargate containers (`awslogs` driver) with 30–90 day retention and alarms on 5xx spikes, unhealthy targets, and RDS CPU/connections. |

---

## 3. Network Architecture & Security Boundaries

- **VPC CIDR:** `10.0.0.0/16` across 2 AZs (`us-east-1a`, `us-east-1b` or target region).
- **Public Subnets:** ALB only (and optional NAT Gateway *only* if outbound `http_fetch` or non-VPC-endpoint AWS API calls are needed; VPC Interface Endpoints for Secrets Manager, ECR, and CloudWatch can avoid NAT costs if `http_fetch` stays disabled).
- **Private App Subnets:** ECS Fargate tasks. No public IPs assigned.
- **Private DB Subnets:** RDS PostgreSQL. Zero internet route.
- **Security Groups (Strict Chaining):**
  - `sg-alb`: Inbound `443/tcp` from `0.0.0.0/0` (plus `80/tcp` redirect to `443`); outbound `8000/tcp` to `sg-ecs`.
  - `sg-ecs`: Inbound `8000/tcp` **only** from `sg-alb`; outbound `5432/tcp` to `sg-rds` and `443/tcp` to AWS endpoints / allowlisted egress.
  - `sg-rds`: Inbound `5432/tcp` **only** from `sg-ecs`; no other inbound rules.

---

## 4. Request & Authentication Lifecycle

1. **Admin Browser -> Dashboard:** Loads static bundle from CloudFront (`https://app.<domain>`). Browser prompts for admin key (held in memory) and sends API requests to `https://api.<domain>` with `x-admin-key` header (CORS restricted to `https://app.<domain>`).
2. **AI Agent / SDK / MCP -> Gateway:** Sends `POST https://api.<domain>/tools/execute` with `x-codedna-token` header.
3. **Gateway Enforcement:**
   - Middleware enforces body size cap (`CODEDNA_MAX_BODY_BYTES`) and rate limit (`CODEDNA_RATE_LIMIT_*`).
   - `execute_tool_request` validates token hash, expiration, revocation, tool schema, scope, policy precedence, and single-use approval (`SELECT ... FOR UPDATE` on PostgreSQL).
   - Audit event is appended transactionally with cryptographic hash-chain (`prev_hash` -> `event_hash`) and emitted as structured JSON to CloudWatch.

---

## 5. Database Connectivity & Migrations

- **SQLAlchemy 2.x** with `QueuePool` (`pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`, `pool_recycle=1800`) and PostgreSQL `connect_timeout=5`.
- **Alembic** migrations run as a dedicated one-off ECS task (`alembic upgrade head`) during deployment *before* rolling new application tasks, preventing race conditions between concurrent app replicas.

---

## 6. Scaling Strategy

- **100–150 users (Initial Launch):** 2x Fargate tasks (`0.5 vCPU / 1 GB RAM`), `db.t4g.micro` or `db.t4g.small` PostgreSQL, CloudFront + S3.
- **500–2,000 users:** ECS Service Auto Scaling on CPU/request count (2 to 6 tasks), RDS vertical scale (`db.t4g.medium` + Multi-AZ) + RDS Proxy if connection counts grow, and optional **ElastiCache Redis** *only* when multi-replica distributed rate limiting becomes required.

---

## 7. Estimated Operational Cost Categories

Exact AWS costs depend on region, traffic volume, and savings plans. Key monthly cost drivers to budget for:
1. **Compute (ECS Fargate):** vCPU-hours + GB-hours for 2 always-on tasks (`0.5 vCPU / 1 GB` each).
2. **Database (RDS PostgreSQL):** Instance class (`db.t4g.micro` / `db.t4g.small`), gp3 storage (20–50 GB), backup storage, and Multi-AZ multiplier (2x if enabled).
3. **Networking (ALB + NAT/VPC Endpoints):** ALB hourly + LCU charges; NAT Gateway hourly + GB processed (can be replaced by VPC endpoints if outbound internet is disabled).
4. **Edge (S3 + CloudFront + Route 53):** Negligible at 100–150 users (typically within or near free tier / low single-digit USD).
5. **Security & Logs (Secrets Manager + CloudWatch):** Per-secret monthly fee + log ingestion/storage per GB.
