# Desi Khana Platform: Standard Operating Procedure (SOP)

Version 1.2, December 2026

This document explains the Desi Khana platform from zero: what it is, how to run it on a Windows laptop, how to test it, what was verified, what is not built yet, and how it is planned to reach production on AWS or Azure. A person who has never used Docker should be able to follow it.

The interactive version of this document is the "Desi Khana Platform SOP" page in the author's Claude artifacts. This file is the same content in a portable form.

---

## 1. Overview

Desi Khana is a home kitchen in Stockholm that serves South Indian (Andhra and Karnataka) food. It currently sells through a third-party delivery platform. This project is the technical foundation for taking and delivering orders directly: a backend made of five small Python services that talk to each other through events.

**Status in one line:** the platform runs end to end on a laptop and has been tested. Cloud deployment (AWS or Azure), Terraform, CI/CD, Helm and monitoring are designed but **not built yet**. Payment and SMS are mocks. There are no real customers on it.

## 2. Requirements (design goals)

| Requirement | Priority |
|---|---|
| Payments never fail silently, no double charges | Must have |
| Handle the dinner rush (5 to 8 PM) by scaling automatically | Must have |
| 99.9% uptime (about 8.7 hours downtime per year) | Must have |
| Order confirmation SMS or email within 60 seconds | Must have |
| No service can read another service's database | Must have |
| Deploy new code without taking the app offline | Must have |
| Real-time driver location tracking | Nice to have |
| Alert engineers before customers notice problems | Nice to have |

These are targets for the production design. The local version covers the service separation and the driver-location part only.

## 3. The five microservices

| Service | Port | Job | Listens to | Publishes |
|---|---|---|---|---|
| api-gateway | 8000 | Login (JWT), rate limit 60 requests/min per user, forwards requests | none | none |
| order-service | 8001 | Creates and reads orders | none | `events:order_created` |
| payment-service | 8002 | Records a mock payment | `events:order_created` | `events:payment_completed` |
| notification-service | 8003 | Stores a mock SMS for every event | all three channels | none |
| delivery-service | 8004 | Delivery records, driver assignment, driver GPS | `events:payment_completed` | `events:driver_assigned` |

Infrastructure: PostgreSQL 15 on port 5432 (one separate database per service) and Redis 7 on port 6379 (event channels and driver locations with a 60 second expiry).

Stack: Python, FastAPI, SQLAlchemy, Pydantic, PostgreSQL, Redis, Docker Compose.

## 4. What happens when a customer places an order

Local version (what runs today):

1. The customer logs in and gets a JWT. They send an order to the gateway.
2. The gateway checks the token, adds the customer id from it, and forwards the order to the order service.
3. The order service saves the order (status `pending`) and publishes `events:order_created`.
4. The payment service hears it, saves a (mock) payment and publishes `events:payment_completed`.
5. The delivery service hears that and creates a delivery record (status `pending`).
6. The notification service listens to every event and stores a message for each step.
7. Assigning a driver publishes `events:driver_assigned`, which produces the last notification.

Production design: the same sequence, but Redis channels are replaced by SQS queues (Service Bus on Azure), payment goes through a real provider such as Stripe, and SMS and email go through SNS and SES (Azure Communication Services). Services never call each other directly. If one service is down, the others keep working and messages wait in the queue.

## 5. Run it on Windows, step by step

### 5.1 Install Docker Desktop

1. Download Docker Desktop for Windows from docker.com and install it. Restart if asked.
2. Open Docker Desktop and wait until it says **Engine running**.
3. If you see "WSL is unresponsive", click Restart. If it persists, open PowerShell as Administrator, run `wsl --install`, then restart the PC.
4. Check it in a new terminal:

```
docker --version
docker compose version
```

### 5.2 Unzip the project

Right-click the zip, choose **Extract All**. The zip often creates a folder inside a folder, both called `desi-khana-platform`. The **inner** one is the real project. You must see `docker-compose.yml` and a `services` folder inside it.

### 5.3 Open a terminal in that folder

Either click the Explorer address bar, type `powershell` and press Enter, or in VS Code open a terminal and run:

```
cd C:\Users\yourname\Downloads\desi-khana-platform\desi-khana-platform
dir
```

`dir` must list `docker-compose.yml`. A prompt that says `C:\WINDOWS\system32` is the wrong place.

### 5.4 Start everything

```
docker compose up --build
```

The first run takes 3 to 10 minutes (it downloads PostgreSQL and Redis and builds five services). Leave this window open. Closing it stops the platform.

### 5.5 Know it is ready

Good signs: `Application startup complete` for each service, `Subscribed to: events:order_created` (payment), `Subscribed to: events:payment_completed` (delivery). Harmless: a warning that `version` is obsolete, and a few "Connecting to Redis..." retries in the first seconds.

Then open http://localhost:8000/docs. If the page loads, the gateway is running.

### 5.6 Everyday controls

| I want to | Command |
|---|---|
| Stop | Ctrl+C in the running window, then `docker compose down` |
| Start again | `docker compose up` |
| Run in the background | `docker compose up -d` |
| See what is running | `docker compose ps` |
| Watch logs | `docker compose logs -f` |
| Restart one service | `docker compose restart order-service` |
| Rebuild after code changes | `docker compose up --build` |
| Wipe all data | `docker compose down -v` |

## 6. Test an order (Windows PowerShell)

Open a second terminal in the project folder.

```powershell
$login = Invoke-RestMethod -Method Post -Uri http://localhost:8000/auth/login -ContentType "application/json" -Body '{"username":"yashu"}'
$h = @{Authorization="Bearer $($login.access_token)"}
$body = '{"restaurant_id":"r1","delivery_address":"123 Drottninggatan, Stockholm","items":[{"item_name":"Chicken Biryani","quantity":2,"unit_price":150}]}'
$order = Invoke-RestMethod -Method Post -Uri http://localhost:8000/orders -Headers $h -ContentType "application/json" -Body $body
$order
Start-Sleep 2
Invoke-RestMethod http://localhost:8004/delivery/$($order.id)
```

Expected: the order with status `pending` and total 300.0, then a delivery record with status `pending`.

Driver step:

```powershell
$d = Invoke-RestMethod -Method Post -Uri http://localhost:8004/delivery/$($order.id)/assign
$d
Invoke-RestMethod -Method Post -Uri http://localhost:8004/delivery/location/$($d.driver_id) -ContentType "application/json" -Body '{"latitude":59.3293,"longitude":18.0686}'
Invoke-RestMethod http://localhost:8004/delivery/location/$($d.driver_id)
Invoke-RestMethod http://localhost:8003/notifications/order/$($order.id)
```

Expected: status `driver_assigned` with an estimate of 30 minutes, the location read back, and three notifications (order created, payment completed, driver assigned).

Notes: the order form in the gateway's Swagger page has no body box because the gateway reads the raw request, so use the commands above. A driver location disappears after 60 seconds on purpose. PowerShell 5.1 shows emoji as odd characters, which is cosmetic.

## 7. What was verified (11 Dec 2026)

Manual end-to-end test on Windows 11 with Docker Desktop. All 7 containers ran together using about 460 MB of memory.

| Check | Result |
|---|---|
| All services start | Pass |
| Redis subscriptions: notification on 3 channels, payment on `order_created`, delivery on `payment_completed` | Pass |
| `GET /health` on the gateway | Pass |
| Login returns a JWT, order placed (2 x Chicken Biryani at 150) | Pass: status `pending`, total 300.0 |
| Delivery record created from the payment event | Pass |
| Driver assignment | Pass: `driver_assigned`, 30 minutes |
| Three notifications in the right order | Pass |
| `.env` excluded from Git | Pass: matched `.gitignore` line 1 |

**Not done yet:** automated tests, load tests, failure tests (a service down while an event is published), the CI pipeline, Terraform, any cloud deployment. Payment and SMS are mocks. No real customers use the platform.

## 8. Put the project on GitHub

1. On github.com create a new empty repository named `desi-khana-platform` (Public for now, no README, no .gitignore, no license).
2. In the project folder:

```
git init
git add .
git status
git check-ignore -v .env
```

`.env` must NOT appear in `git status`, and the second command must print a line mentioning `.gitignore`. If it prints nothing, stop and do not push.

3. Save and upload:

```
git commit -m "Desi Khana platform: event-driven microservices on Docker Compose"
git branch -M main
git remote add origin https://github.com/yashbc1992/desi-khana-platform.git
git push -u origin main
```

If Git says "Author identity unknown", first run `git config --global user.name "Your Name"` and `git config --global user.email "you@example.com"`. Later changes: `git add .`, `git commit -m "what changed"`, `git push`.

## 9. How the code is organised

| File | What it does |
|---|---|
| `app/main.py` | Starts the FastAPI app, connects to Redis, subscribes to channels, creates tables on startup |
| `app/models.py` | SQLAlchemy classes, one per database table |
| `app/schemas.py` | Pydantic classes: the shape and checks of requests and responses |
| `app/database.py` | The PostgreSQL connection and per-request session |
| `app/routes/*.py` | The endpoints, which save data and publish events |
| `Dockerfile`, `requirements.txt` | How the service image is built and which libraries it needs |

Known gap: a typed request model in the gateway would make the Swagger order form work.

## 10. Troubleshooting

| What you see | Why | What to do |
|---|---|---|
| `unzip` is not recognized | Windows has no unzip | Right-click the zip, Extract All |
| `docker` is not recognized | Docker Desktop missing or not restarted | Install it, restart, open a new terminal |
| "WSL is unresponsive" | WSL is stuck | Restart in the dialog, or `wsl --install` as Administrator, then reboot |
| `no configuration file provided: not found` | Terminal is not in the project folder | `cd` into the folder with `docker-compose.yml` and check with `dir` |
| A folder inside a folder | The zip extracted one level deeper | Use the inner folder |
| `version` is obsolete | Newer Docker does not need it | Ignore |
| Cannot connect to the Docker daemon | Docker Desktop is not running | Open it and wait for Engine running |
| Port already allocated | Another program uses 8000 to 8004, 5432 or 6379 | Stop it, or change the left port number in `docker-compose.yml` |
| "Connecting to Redis..." repeats at start | Services started before Redis was ready | Wait, they retry every 3 seconds |
| `make` is not recognized | Make is not on Windows | Use the `docker compose` commands |
| Authentication error on `/orders` | Missing or expired token | Log in again |
| 429 rate limit | More than 60 requests per minute | Wait a minute |
| 404 driver location | Locations expire after 60 seconds | Send the location again |
| Changed code, nothing changes | Old image in use | `docker compose up --build` |

## 11. Design decisions (ADRs)

The full records are in `docs/adr`. Summary:

- **ADR-001, queue messaging instead of direct calls.** With direct calls a slow service can make others hang (for example a slow notification service delaying payments during a rush). This is a design risk the decision avoids, not an incident that happened. Trade-off: notifications can arrive late during an outage. Kafka was rejected as too complex for the target scale.
- **ADR-002, EKS instead of ECS or bare EC2.** Independent scaling per service, self-healing, and Kubernetes skills and configs that move between clouds. Trade-off: a steeper learning curve.
- **ADR-003, PostgreSQL instead of DynamoDB.** Orders have relationships and need transactions and joins. Driver locations, which are simple and fast-changing, stay in Redis.

Technology choices: FastAPI for all services (one language and one pattern five times, built-in async and automatic API docs); JWT for login (the gateway verifies the token without a database lookup); Redis for driver locations and rate-limit counters (fast and temporary). Orders, payments and users are never stored only in Redis.

Known limitation: Redis pub/sub does not store messages. A service that is down when an event is published misses it. This is the main reason the production plan uses managed queues with dead-letter queues.

## 12. Taking it to production on AWS or Azure (planned, not built)

| Job | Local (today) | AWS (primary design) | Azure (equivalent) |
|---|---|---|---|
| Run containers | Docker Compose | EKS | AKS |
| Container images | Local build | ECR | Azure Container Registry |
| Messages | Redis pub/sub | SQS with dead-letter queues | Service Bus |
| Database | PostgreSQL container | RDS PostgreSQL Multi-AZ | Azure Database for PostgreSQL |
| Driver locations | Redis | ElastiCache | Azure Cache for Redis |
| Secrets | `.env` | Secrets Manager | Key Vault |
| Notifications | Mock SMS | SNS, SES | Azure Communication Services |
| Infrastructure as code | none | Terraform | Terraform or Bicep |
| CI/CD | none | GitHub Actions, then Argo CD | GitHub Actions, then Argo CD or Flux |
| Monitoring | logs only | CloudWatch, Prometheus, Grafana | Azure Monitor, Prometheus, Grafana |

Planned order of work:

1. Automated tests and a GitHub Actions pipeline (`ci.yml` is an empty placeholder today).
2. Terraform for the network, cluster, database and registry (the `terraform/` folder is empty today).
3. Helm charts for the five services, then Argo CD deployment.
4. Replace Redis pub/sub with SQS or Service Bus. This is a code change in the services.
5. Secrets in the cloud secret manager, private networking, least-privilege roles, image scanning.
6. Central logs, metrics, dashboards and alerts.
7. Autoscaling, health checks, backups and a tested restore.

Cost note: a cluster, a Multi-AZ database and NAT gateways cost money every hour. The plan is to build with Terraform, test, and destroy the environment when not in use.

CI/CD target flow: push to GitHub, run tests, build and scan the image, push it to the registry, update the Helm chart, Argo CD rolls the new version out with no downtime.

## 13. Security and repository visibility

The repository is public only while the project is at the local demo stage. It will not stay public once the project moves to real cloud infrastructure and real customers:

- A public repo shows how the system is built and secured, which helps an attacker even without a password.
- A secret committed once stays in Git history after it is deleted, and bots scan public repos within minutes.
- Real orders, addresses and phone numbers bring GDPR duties.

Today no real secrets are in the repo: `.env` is gitignored, `.env.example` holds local placeholders only, and payment and SMS are mocks. For production the repo becomes private, or is split into a public demo repo (code with mock data) and a private infrastructure repo (Terraform, Helm values, config). Secrets live only in AWS Secrets Manager or Azure Key Vault. Secret scanning and branch protection are turned on, and any credential that was ever committed is treated as leaked and rotated.

## 14. Status and timeline

Done: local platform, event flow tested, SOP, README, three ADRs.
To do: automated tests, CI/CD pipeline, Terraform, Helm charts, monitoring, cost estimate, incident runbook, the SQS switch, the cloud deployment.

## 15. Glossary

- **Microservice:** a small program with one job. Here, five of them working together.
- **Docker, container, image:** a container is a sealed box holding a program and what it needs. An image is the recipe it is made from. Docker runs them.
- **Docker Compose:** starts many containers from one file, `docker-compose.yml`.
- **API, endpoint:** a door programs use to talk to a service. `/orders` is one endpoint.
- **API gateway:** the single front door that checks who you are and forwards your request.
- **JWT:** a signed digital ticket received at login and shown on every request. The signing secret lives in `.env`.
- **Redis:** a very fast in-memory store, used here as an event message board and for short-lived driver locations.
- **Pub/sub:** one service announces an event on a channel and any service listening to it hears it.
- **Queue (SQS):** a waiting line for messages on AWS. If a service is down, messages wait until it is back.
- **PostgreSQL:** the database that stores orders, payments, notifications and deliveries on disk.
- **FastAPI:** the Python framework each service is built with. It also generates the `/docs` page.
- **Uvicorn:** the small web server that runs a FastAPI service inside its container.
- **SQLAlchemy, ORM:** a Python library that lets code use PostgreSQL through Python classes instead of hand-written SQL.
- **Pydantic:** checks that incoming and outgoing data has the right shape (`schemas.py`).
- **Swagger, `/docs`:** the auto-generated page where you can see and try a service's endpoints.
- **localhost, port:** localhost is your own computer. The number after it picks which program answers.
- **`.env` file:** a small file of local settings and secrets, kept out of GitHub by `.gitignore`.
- **Kubernetes, EKS, AKS:** software that runs and scales many containers. EKS is Amazon's managed version, AKS is Microsoft's.
- **Terraform:** describes cloud infrastructure in code so it can be created and repeated reliably.
- **CI/CD:** automatic checking and delivery of code each time it is pushed.
- **ADR:** Architecture Decision Record, a short note explaining why a design choice was made.
- **Repository, commit, push:** a repository is the project folder tracked by Git. A commit is a saved snapshot. A push uploads commits to GitHub.
