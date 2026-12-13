# ShardEngine

ShardEngine is a parallel `pytest` execution engine and web dashboard that distributes test suites across isolated, resource-constrained Docker containers, balances shard workloads using historical test durations, streams live logs, and detects flaky tests.

---

## Features

- **Parallel Sharded Execution:** Splits a `pytest` suite across `1–16` shards executed concurrently via `ThreadPoolExecutor` (`RunCoordinator`).
- **Smart LPT Load Balancing (EWMA):** Uses Longest Processing Time First (`heapq`) backed by Exponentially Weighted Moving Average (`ALPHA = 0.3`) test durations stored in `TestsStats` to balance estimated runtime across shards.
- **Strict Docker Sandboxing:**
  - Networking disabled (`network_mode="none"`).
  - Read-only root filesystem (`read_only=True`) with a `64m` in-memory `/tmp` `tmpfs` and read-only `/workspace` mount.
  - Per-shard CPU (`SHARD_NANO_CPUS`) and RAM (`SHARD_MEM_LIMIT`, swap disabled) enforcement — memory violations immediately report `OOM_KILLED` (`ExitCode 137`).
  - Background timeout watchdog (`SHARD_TIMEOUT`) that terminates hung containers (`TIMEOUT`) and guarantees container cleanup (`container.remove(force=True)`).
- **Fault-Tolerant JUnit XML Parsing:** Collects structured per-test outcomes (`PASSED`, `FAILED`, `ERROR`, `SKIPPED`), durations, and failure tracebacks.
- **Flaky Test Detection:** Identifies tests with alternating `PASSED` and `FAILED` outcomes over recent runs, ranked by status flips and failure rate.
- **Interactive Web Dashboard:**
  - **Runs (`/`):** Launch new runs (real Docker or Fake demo mode), filter by status or `run_id`, and paginate execution history.
  - **Run Detail (`/runs/<run_id>/`):** Inspect shard statuses, exit codes, expandable test tracebacks, live-polled container logs, and a Chart.js estimated vs. actual shard balance chart.
  - **Flaky Tests (`/flaky/`):** View detected flaky tests and plot per-test execution duration history across runs.
  - **Statistics (`/stats/`):** Track overall clean run rate, average duration, total duration trends, and pass rates per run.

---

## Project Structure

```text
ShardEngine/
├── config/                  # Django project configuration (settings, URLs, WSGI/ASGI)
├── runner_core/             # Decoupled test discovery, LPT scheduler, coordinator & Docker sandbox
│   ├── contracts.py         # Shared dataclasses (RunnerConfig, ShardTask, ShardResult, TestCaseOutcome)
│   ├── discovery.py         # Static pytest test node discovery
│   ├── scheduler.py         # Min-heap LPT shard balancing algorithm
│   ├── coordinator.py       # Multi-threaded shard runner & batched log flusher
│   ├── docker_sandbox.py    # Ephemeral Docker container lifecycle & resource limits
│   └── junit_parser.py      # JUnit XML outcome & traceback parser
├── runs/                    # Django app (models, background run service, JSON API, dashboard UI)
│   ├── management/commands/ # `seed_demo` command for generating realistic demo history
│   ├── static/runs/         # Dashboard stylesheet
│   ├── templates/runs/      # Dashboard HTML templates (Runs, Detail, Flaky, Statistics)
│   ├── api.py & api_urls.py # JSON REST API endpoints
│   ├── models.py            # Run, Shard, TestResult, LogChunk, TestsStats
│   ├── services.py          # Background run launcher, DB callbacks, EWMA & flaky detection
│   └── views.py & urls.py   # Web dashboard views & routes
├── sample_target_repo/      # Sample pytest suite (fast, slow, failing, OOM, and timeout tests)
├── Dockerfile               # Web dashboard container image
├── Dockerfile.runner        # Isolated pytest runner image (`runner-base:latest`)
├── docker-compose.yml       # Docker Compose setup for the web dashboard
└── requirements.txt         # Python dependencies
```

---

## Quick Start (Docker Compose)

### 1. Build the isolated runner image

```bash
docker build -t runner-base:latest -f Dockerfile.runner .
```

### 2. Configure `.env`

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

Update `HOST_REPOS_DIR` and `HOST_ARTIFACTS_DIR` in `.env` with the **absolute paths on your host machine** to `sample_target_repo` and `artifacts` (required because the web container spawns sibling runner containers via `/var/run/docker.sock`):

```env
# Example (Windows)
HOST_REPOS_DIR=C:/path/to/ShardEngine/sample_target_repo
HOST_ARTIFACTS_DIR=C:/path/to/ShardEngine/artifacts

# Example (Linux / macOS)
HOST_REPOS_DIR=/home/user/ShardEngine/sample_target_repo
HOST_ARTIFACTS_DIR=/home/user/ShardEngine/artifacts
```

### 3. Start the web dashboard

```bash
docker compose up --build
```

Open **`http://localhost:8000/`** in your browser.

### 4. (Optional) Seed demo data & create an admin user

In a second terminal while Compose is running:

```bash
docker compose exec web python manage.py seed_demo
docker compose exec web python manage.py createsuperuser
```

Django Admin is available at **`http://localhost:8000/admin/`**.

---

## Local Development (Without Docker Compose)

You can run the Django dashboard directly on your machine and use **Fake mode** in the UI to simulate shard runs without needing Docker containers:

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Then visit **`http://127.0.0.1:8000/`**, check **Fake mode** in the Start Run form, and click **Start Run**.

---

## Dashboard Routes & JSON API

### Web UI

| Route | Description |
| :--- | :--- |
| `/` | Paginated list of runs, status/ID filters, and Start Run form |
| `/runs/<run_id>/` | Run details, shard balance chart, live logs, shards & test tracebacks |
| `/flaky/` | Detected flaky tests table and per-test duration chart across runs |
| `/stats/` | KPI summary cards, duration trend chart, and pass rate chart |
| `/admin/` | Django Admin interface for `Run`, `Shard`, `TestResult`, `LogChunk`, `TestsStats` |

### JSON API

| Method & Endpoint | Description |
| :--- | :--- |
| `GET /api/runs/` | List the 50 most recent runs |
| `POST /api/runs/start/` | Start a run (`{"shard_cnt": 3, "fake": false}`) |
| `GET /api/runs/<run_id>/` | Detailed run summary including shards and test outcomes |
| `GET /api/runs/<run_id>/logs/?after=<id>` | Incremental log polling endpoint |
| `GET /api/flaky/` | List detected flaky tests with flip counts and fail rates |
| `GET /api/tests/history/?node_id=<id>` | Execution history and durations for a specific test |
| `GET /api/stats/` | Completed run metrics and overall clean run rate |

---

## Testing

Run the Django system checks and automated test suite:

```bash
python manage.py check
python manage.py test
```

Standalone `runner_core` verification scripts:

```bash
python test.py
python test_parser_manual.py
python test_sandbox_manual.py
```
