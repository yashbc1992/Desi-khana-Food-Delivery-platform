# Desi Khana Platform

An event-driven food-delivery backend built as five Python microservices. It is the technical foundation for Desi Khana, a home kitchen in Stockholm that serves South Indian (Andhra and Karnataka) food and currently sells through a third-party delivery platform.

Everything runs on one laptop with Docker Compose. No cloud account and no cost.

**Status:** runs end to end locally (verified, see [Test results](#test-results)). The next goal is a production-grade deployment on a public cloud (AWS first, Azure as an equivalent option). That version is designed and documented but **not built yet**, see [Taking it to production](#taking-it-to-production-aws-or-azure) and the [Roadmap](#roadmap).

---

## Table of contents

1. [What it does](#what-it-does)
2. [Architecture](#architecture)
3. [The microservices](#the-microservices)
4. [Run it (Windows, Mac, Linux)](#run-it)
5. [Test it by hand](#test-it-by-hand)
6. [Test results](#test-results)
7. [Everyday commands](#everyday-commands)
8. [Troubleshooting](#troubleshooting)
9. [Design decisions](#design-decisions)
10. [Taking it to production (AWS or Azure)](#taking-it-to-production-aws-or-azure)
11. [Security and repository visibility](#security-and-repository-visibility)
12. [Who is this useful for](#who-is-this-useful-for)
13. [Roadmap](#roadmap)
14. [Project structure](#project-structure)

---

## What it does

A customer logs in, places an order, and the platform handles the rest through events:

1. The order is saved.
2. A payment is recorded.
3. A delivery record is created.
4. A driver can be assigned and report GPS positions.
5. The customer gets a notification at every step.

Payment and SMS are **mocked** locally. No real money moves and no real SMS is sent.

## Architecture

```
Client
  |
  v
API Gateway :8000   JWT login, rate limit (60 req/min/user), routing
  |
  +--> Order Service         :8001   saves orders, publishes events
  +--> Payment Service       :8002   reacts to new orders, records payment
  +--> Notification Service  :8003   listens to all events, stores messages
  +--> Delivery Service      :8004   creates deliveries, assigns drivers, GPS

PostgreSQL :5432   one database per service
Redis      :6379   event channels + live driver locations (60 s expiry)
```

### Event flow

```
POST /orders
   |
Order Service saves order --> publishes  events:order_created
                                  |
                                  +--> Payment Service saves payment --> publishes events:payment_completed
                                  |                                          |
                                  |                                          +--> Delivery Service creates delivery (pending)
                                  |
                                  +--> Notification Service stores "order placed"

POST /delivery/{order_id}/assign --> publishes events:driver_assigned --> Notification Service stores "driver assigned"
```

## The microservices

| Service | Port | Job | Listens to | Publishes |
|---|---|---|---|---|
| api-gateway | 8000 | Login (JWT), rate limiting, forwards requests | - | - |
| order-service | 8001 | Creates and reads orders | - | `events:order_created` |
| payment-service | 8002 | Records a (mock) payment | `events:order_created` | `events:payment_completed` |
| notification-service | 8003 | Stores a (mock) SMS per event | all three channels | - |
| delivery-service | 8004 | Delivery records, driver assignment, driver GPS | `events:payment_completed` | `events:driver_assigned` |

Stack: Python, FastAPI, SQLAlchemy, PostgreSQL 15, Redis 7, Docker Compose.

---

## Run it

**You need:** Docker Desktop (Windows or Mac) or Docker with the Compose plugin (Linux). Nothing else.

```bash
git clone https://github.com/yashbc1992/Desi-khana-Food-Delivery-platform.git
cd Desi-khana-Food-Delivery-platform
docker compose up --build
```

- First start takes 3 to 10 minutes (downloads images, builds five services). Later starts take under a minute.
- Leave that terminal open. Closing it stops the platform.
- You will see a harmless warning that `version` is obsolete.
- Ready when each service logs `Application startup complete` and you see `Subscribed to: events:order_created` (payment) and `Subscribed to: events:payment_completed` (delivery).
- Open http://localhost:8000/docs. If the page loads, the gateway is up.

Optional: copy `.env.example` to `.env` to set your own `JWT_SECRET`. The compose file also works with the default.

On Windows, `make` is not installed by default, so use the `docker compose` commands in this README instead of `make up`.

## Test it by hand

Open a second terminal in the project folder.

### Windows PowerShell

```powershell
# 1. Log in and place an order
$login = Invoke-RestMethod -Method Post -Uri http://localhost:8000/auth/login -ContentType "application/json" -Body '{"username":"yashu"}'
$h = @{Authorization="Bearer $($login.access_token)"}
$body = '{"restaurant_id":"r1","delivery_address":"123 Drottninggatan, Stockholm","items":[{"item_name":"Chicken Biryani","quantity":2,"unit_price":150}]}'
$order = Invoke-RestMethod -Method Post -Uri http://localhost:8000/orders -Headers $h -ContentType "application/json" -Body $body
$order

# 2. See what the events did
Start-Sleep 2
Invoke-RestMethod http://localhost:8002/payments/$($order.id)
Invoke-RestMethod http://localhost:8004/delivery/$($order.id)

# 3. Assign a driver and send a GPS position
$d = Invoke-RestMethod -Method Post -Uri http://localhost:8004/delivery/$($order.id)/assign
$d
Invoke-RestMethod -Method Post -Uri http://localhost:8004/delivery/location/$($d.driver_id) -ContentType "application/json" -Body '{"latitude":59.3293,"longitude":18.0686}'
Invoke-RestMethod http://localhost:8004/delivery/location/$($d.driver_id)

# 4. Read all notifications for the order
Invoke-RestMethod http://localhost:8003/notifications/order/$($order.id)
```

### Mac / Linux (curl)

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H 'Content-Type: application/json' -d '{"username":"yashu"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl -X POST http://localhost:8000/orders \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"restaurant_id":"r1","delivery_address":"123 Drottninggatan, Stockholm","items":[{"item_name":"Chicken Biryani","quantity":2,"unit_price":150}]}'

# then, with the order id from the reply:
curl http://localhost:8002/payments/ORDER_ID
curl http://localhost:8004/delivery/ORDER_ID
curl -X POST http://localhost:8004/delivery/ORDER_ID/assign
curl http://localhost:8003/notifications/order/ORDER_ID
```

Note: the `POST /orders` form in the gateway's Swagger page (`/docs`) shows no body box, because the gateway reads the raw request. Use the commands above for order creation.

---

## Test results

Manual end-to-end test, run on Windows 11 with Docker Desktop on 11 Dec 2026. A fresh start brought up all 7 containers (5 services, PostgreSQL, Redis) using about 460 MB of memory.

| Check | Result |
|---|---|
| All services start, `Application startup complete` | Pass |
| Redis subscriptions: notification listens to 3 channels, payment to `order_created`, delivery to `payment_completed` | Pass |
| `GET /health` on gateway | Pass, `{"status":"ok","service":"api-gateway"}` |
| Login returns a JWT | Pass |
| `POST /orders` (2 x Chicken Biryani at 150) | Pass, status `pending`, total `300.0`, customer taken from the token |
| Delivery record created automatically | Pass, linked to the same order id, status `pending` |
| Assign driver | Pass, status `driver_assigned`, 30 minute estimate |
| Notifications for the order | Pass, three messages in order: `order_created`, `payment_completed`, `driver_assigned` |
| `.env` is excluded from Git | Pass, `git check-ignore -v .env` matches `.gitignore` line 1 |

Not covered yet: automated tests, load tests, failure cases (a service down while events are published). See [Roadmap](#roadmap).

---

## Everyday commands

```bash
docker compose up -d                      # start in the background
docker compose ps                         # what is running
docker compose logs -f                    # watch all logs
docker compose logs -f order-service      # watch one service
docker compose restart order-service      # restart one service
docker compose up --build                 # rebuild after code changes
docker compose down                       # stop
docker compose down -v                    # stop AND wipe all data

docker exec -it dk-postgres psql -U desikhana -d orders_db   # database shell
docker exec -it dk-redis redis-cli                           # Redis shell
```

## Troubleshooting

| What you see | Why | Fix |
|---|---|---|
| `no configuration file provided: not found` | Terminal is not in the project folder | `cd` into the folder that contains `docker-compose.yml` (the zip may extract one folder deeper) |
| `docker` is not recognized | Docker Desktop is not installed or not started | Install it, wait for "Engine running", open a new terminal |
| Docker Desktop: "WSL is unresponsive" | WSL is stuck | Click Restart. If it persists, run `wsl --install` in an Administrator PowerShell, then reboot |
| `make` is not recognized | Windows has no make | Use the `docker compose` commands |
| `port is already allocated` | Another program uses 8000-8004, 5432 or 6379 | Stop it, or change the left number of that port in `docker-compose.yml` |
| Repeated "Connecting to Redis..." at start | Services started before Redis was ready | Wait. They retry every 3 seconds |
| 429 Rate limit exceeded | Over 60 requests per minute for one user | Wait a minute |
| 404 on driver location | Locations expire after 60 seconds on purpose | Send the location again |
| Strange characters instead of emoji | Windows PowerShell 5.1 cannot draw emoji | Cosmetic only |

---

## Design decisions

Written up as short Architecture Decision Records in [`docs/adr`](docs/adr):

- [ADR-001](docs/adr/ADR-001-sqs-vs-direct-calls.md): queue messaging instead of direct service calls
- [ADR-002](docs/adr/ADR-002-eks-vs-ecs-vs-ec2.md): EKS vs ECS vs EC2
- [ADR-003](docs/adr/ADR-003-rds-vs-dynamodb.md): RDS vs DynamoDB

Key choices:

- **One database per service.** No shared tables, so services can change independently.
- **Events instead of direct calls.** The order service does not know the payment service exists. New services can subscribe without touching old ones.
- **Driver GPS in Redis with a 60 second expiry.** Locations update often and only the latest matters, so a database write per ping is wasted work.
- **JWT at the gateway only.** Internal services trust the gateway and are not meant to be exposed publicly.

Known limitation: Redis pub/sub does not store messages. If a service is down while an event is published, it misses that event. This is why the production plan uses managed queues (SQS on AWS, Service Bus on Azure) with dead-letter queues.

## Taking it to production (AWS or Azure)

The local setup proves the services and the event flow. The goal of this project is to run the same services the way a real production system runs: on managed cloud services, created by code, deployed automatically, monitored, and recoverable. **None of the cloud part is built yet.** This section is the plan and the order of work.

### What "production level" means here

| Area | Local today | Production target |
|---|---|---|
| Runtime | Docker Compose on one laptop | Kubernetes cluster across several availability zones |
| Messaging | Redis pub/sub (messages are lost if a service is down) | Managed queue with retries and dead-letter queue |
| Database | One PostgreSQL container | Managed PostgreSQL with backups and Multi-AZ failover |
| Secrets | `.env` file | Cloud secret manager, no secrets in code or images |
| Infrastructure | Created by hand | Created from code (Terraform), reviewed in pull requests |
| Deployment | `docker compose up` | CI builds and tests, then GitOps deploys to the cluster |
| Observability | `docker compose logs` | Central logs, metrics, dashboards and alerts |
| Security | Shared local secret | Private subnets, least-privilege roles, image scanning, TLS |

### Service mapping

| Job | Local | AWS (primary design) | Azure (equivalent) |
|---|---|---|---|
| Run containers | Docker Compose | EKS | AKS |
| Container images | Local build | ECR | Azure Container Registry |
| Messages between services | Redis pub/sub | SQS (+ SNS for fan-out), dead-letter queues | Service Bus queues and topics |
| Database | PostgreSQL container | RDS PostgreSQL, Multi-AZ | Azure Database for PostgreSQL Flexible Server |
| Driver locations | Redis (60 s expiry) | ElastiCache Redis | Azure Cache for Redis |
| Secrets | `.env` | Secrets Manager | Key Vault |
| Notifications | Mock SMS | SNS / SES | Azure Communication Services |
| Infrastructure as code | none | Terraform | Terraform (or Bicep) |
| CI/CD | none | GitHub Actions, then Argo CD (GitOps) | GitHub Actions, then Argo CD or Flux |
| Monitoring | logs only | CloudWatch, Prometheus, Grafana | Azure Monitor, Prometheus, Grafana |

The application code stays the same. Mostly the messaging layer changes, because the services must publish to and read from a queue instead of Redis channels. That is a code change, not only configuration.

### Planned order of work

1. **Tests and CI.** Add automated tests and a GitHub Actions pipeline that builds the images and runs the tests on every push.
2. **Infrastructure as code.** Terraform for the network (VPC with public and private subnets), the Kubernetes cluster, the managed database and the container registry.
3. **Containers to the cluster.** Helm charts for the five services, deployed first by hand, then by Argo CD from this repository.
4. **Managed messaging.** Replace Redis pub/sub with SQS (or Service Bus), with a dead-letter queue and retry handling. Keep Redis only for driver locations.
5. **Secrets and security.** Move secrets to the cloud secret manager, put databases in private subnets, give each service its own least-privilege role, scan images in CI.
6. **Observability.** Central logs, metrics and dashboards, plus alerts on error rate and queue depth.
7. **Resilience.** Autoscaling, health checks, backups, and a tested restore.

### Why AWS first, Azure also

The design and the written decisions in [`docs/adr`](docs/adr) are for AWS. Azure has a matching service for every part, so the same architecture can be built there. The aim is to show the pattern, not to depend on one vendor.

### Cost note

A cluster, a Multi-AZ database and NAT gateways cost real money every hour they run. The plan is to build with Terraform, test, and destroy the environment when not in use.

---

## Security and repository visibility

**This repository is public only while the project is at the local, demo stage.** It is public so the design and code can be reviewed. It will not stay public once the project moves to real cloud infrastructure and a real business workload, for these reasons:

- **A public repo exposes how the system is built and secured.** Network layout, account structure, role names and deployment details help an attacker, even when no password is in the code.
- **Secrets leak easily.** A key committed once stays in Git history even after it is deleted, and public repos are scanned by bots within minutes.
- **A live system serves real customers.** Real orders, addresses and phone numbers mean the platform has to follow privacy rules (GDPR in Sweden), which is a reason to limit who can see the infrastructure.

What is done today:

- No real secrets are in this repo. `.env` is excluded by `.gitignore`, and `.env.example` contains only local placeholder values that must be changed in any real deployment.
- Payment and SMS are mocked, so there are no provider keys.

What will change for production:

- The repository will be made **private**, or split into a public demo repo (application code with mock data) and a **private** infrastructure repo (Terraform, Helm values, environment config).
- Secrets live only in the cloud secret manager (AWS Secrets Manager or Azure Key Vault), never in Git.
- Secret scanning and branch protection are turned on, and access is given per person.
- Any credential that was ever committed is treated as leaked and rotated.

---

## Who is this useful for

- **Desi Khana itself.** The starting point for taking orders directly instead of only through a third-party platform. It is a prototype today, not a production system.
- **Customers and drivers (future).** Order tracking and delivery updates are the features this backend is built to support.
- **Engineers learning microservices.** A small, complete example of services, events, JWT, Docker Compose and per-service databases that starts with one command.
- **Hiring managers and recruiters.** A working example of the author's DevOps and platform engineering approach: containerised services, event-driven design, documented decisions, and an honest list of what is still to build.

## Roadmap

- [x] Five services running locally with Docker Compose
- [x] Event flow verified end to end
- [x] Architecture decision records
- [ ] Fix the Swagger order form (typed request model in the gateway)
- [ ] Automated tests and a GitHub Actions workflow (`.github/workflows/ci.yml` is empty today)
- [ ] Terraform for VPC, Kubernetes cluster (EKS), database (RDS) and registry (the `terraform/` folder is empty today)
- [ ] Replace Redis pub/sub with SQS for guaranteed delivery (Service Bus on Azure)
- [ ] Helm charts and Argo CD deployment
- [ ] Secrets Manager (Key Vault on Azure), private networking, image scanning
- [ ] Move the repo to private (or split into public demo and private infra repos) before any real deployment
- [ ] Monitoring (Prometheus, Grafana, cloud-native logs and alerts)
- [ ] Azure variant of the Terraform (AKS, Service Bus, Key Vault)

## Project structure

```
Desi-khana-Food-Delivery-platform/
  docker-compose.yml        all containers and how they connect
  Makefile                  shortcuts (needs make; not on Windows by default)
  .env.example              safe template for settings (copy to .env)
  scripts/init-db.sql       creates the four databases on first start
  docs/adr/                 design decision records
  terraform/                AWS infrastructure code (empty, planned)
  .github/workflows/        CI pipeline (empty, planned)
  services/
    api-gateway/            routing, JWT, rate limit
    order-service/          orders (models, schemas, routes)
    payment-service/        payments
    notification-service/   notifications
    delivery-service/       deliveries, drivers, GPS
```

`.env` holds a local secret and is excluded from Git by `.gitignore`.
