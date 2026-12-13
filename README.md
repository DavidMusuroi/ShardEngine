# ShardEngine

## Docker Sandbox & Execution Engine

ShardEngine executes test shards inside isolated, ephemeral Docker containers and collects structured per-test metrics via JUnit XML reports. The execution layer (`runner_core`) is completely decoupled from Django and designed to run safely across multiple worker threads.

### Project Structure

* **`Dockerfile.runner`** — Minimal `python:3.12-slim` runner image with `pytest` pre-installed, configured to run under a dedicated non-root user (`runneruser`).
* **`runner_core/contracts.py`** — Defines the shared data structures (`RunnerConfig`, `ShardTask`, `TestCaseOutcome`, `ShardResult`) and loads environment-based paths and resource limits (`HOST_REPOS_DIR`, `HOST_ARTIFACTS_DIR`, `LOCAL_ARTIFACTS_DIR`, `SHARD_TIMEOUT`, `SHARD_MEM_LIMIT`, `SHARD_NANO_CPUS`).
* **`runner_core/docker_sandbox.py`** — Implements `execute_shard(task, config, on_log_line)`, managing the full lifecycle of each container: provisioning, resource constraints, live line-buffered log streaming, timeout enforcement, exit-code mapping, and guaranteed cleanup.
* **`runner_core/junit_parser.py`** — Fault-tolerant JUnit XML parser that extracts individual test outcomes, execution durations, and failure tracebacks while preserving exact `pytest` node IDs (`file.py::test_name`).
* **`sample_target_repo/`** — Controlled dummy test suite (`test_fast.py`, `test_slow.py`, `test_fail.py`, `test_oom.py`, `test_timeout.py`) used to simulate normal, slow, failing, memory-leaking, and hanging workloads.
* **`test_parser_manual.py` & `test_sandbox_manual.py`** — Standalone verification scripts that validate XML parsing and launch 4 parallel containers simultaneously via `ThreadPoolExecutor`.

### Security & Reliability Guarantees

* **Strict Sandboxing:** Containers run with networking disabled (`network_mode="none"`), a read-only root filesystem (`read_only=True`) backed by a 64 MB in-memory `tmpfs` for `/tmp`, and read-only source mounts (`/workspace:ro`).
* **CPU & Memory Enforcement:** Each shard is capped via `nano_cpus` and strict RAM limits (`mem_limit` with swap disabled via `memswap_limit`). Memory violations trigger an immediate kernel kill (`ExitCode 137` -> `OOM_KILLED`).
* **Timeout Watchdog:** A background `threading.Timer` terminates runaway containers (`container.kill()`) once `shard_timeout` expires, unblocking log streams and marking the shard as `TIMEOUT`.
* **Thread-Safety & Zero Orphan Containers:** Each call instantiates its own Docker SDK client, container name (`shard-{run_id}-{shard_index}`), and XML report file, with forced container removal (`container.remove(force=True)`) guaranteed inside a `finally` block.

## Setup & Running

### 1. Build the runner image

```bash
docker build -t runner-base:latest -f Dockerfile.runner .
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Update `HOST_REPOS_DIR` and `HOST_ARTIFACTS_DIR` in `.env` to absolute paths on your host machine pointing to `sample_target_repo` and `artifacts`.

### 3. Start the web dashboard with Docker Compose

```bash
docker compose up --build
```

The dashboard will be available at `http://localhost:8000/`.

### 4. Local development (without Docker Compose)

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

### 5. Running tests

```bash
python manage.py test
```
