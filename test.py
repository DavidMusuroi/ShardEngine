from __future__ import annotations

from collections.abc import Callable
import random
import time

from runner_core.contracts import (
    RunnerConfig,
    ShardResult,
    ShardTask,
    TestCaseOutcome,
)
from runner_core.coordinator import RunCoordinator
from runner_core.discovery import discover_tests
from runner_core.scheduler import build_shard_tasks


def fake_docker_executor(
    task: ShardTask,
    config: RunnerConfig,
    on_log_line: Callable[[str], None] | None,
) -> ShardResult:
    start = time.monotonic()
    outcomes: list[TestCaseOutcome] = []

    for test_id in task.test_node_ids:
        t0 = time.monotonic()
        if on_log_line is not None:
            on_log_line(f"[shard-{task.shard_index}] Running {test_id}...\n")
        time.sleep(random.uniform(0.2, 0.6))
        if on_log_line is not None:
            on_log_line(f"[shard-{task.shard_index}] Finished {test_id} -> PASSED\n")

        outcomes.append(
            TestCaseOutcome(
                node_id=test_id,
                status="PASSED",
                duration_seconds=round(time.monotonic() - t0, 3),
            )
        )

    return ShardResult(
        run_id=task.run_id,
        shard_index=task.shard_index,
        status="PASSED",
        exit_code=0,
        duration_seconds=round(time.monotonic() - start, 3),
        outcomes=outcomes,
    )


def faulty_docker_executor(
    task: ShardTask,
    config: RunnerConfig,
    on_log_line: Callable[[str], None] | None,
) -> ShardResult:
    if task.shard_index == 1:
        raise RuntimeError("Simulated Docker container crash on shard 1")
    return fake_docker_executor(task, config, on_log_line)


def handle_log_batch(shard_index: int, lines: list[str]) -> None:
    joined = "".join(lines).rstrip()
    print(f"\n--- [LOG BATCH | Shard {shard_index} | {len(lines)} lines] ---\n{joined}")


def handle_shard_complete(result: ShardResult) -> None:
    print(
        f"==> [CALLBACK] Shard {result.shard_index} done: "
        f"status={result.status}, duration={result.duration_seconds}s"
    )


def main() -> None:
    # 1. Discovery
    nodes = discover_tests("sample_target_repo")
    print(f"1. DISCOVERY ({len(nodes)} tests found):\n   {nodes}\n")

    # 2. Scheduler (LPT with simulated historical durations)
    historical = {
        "test_timeout.py::test_infinite_hang": 10.0,
        "test_slow.py::test_heavy_computation": 5.0,
    }
    tasks = build_shard_tasks(
        run_id="run-test-001",
        address_list=nodes,
        shard_cnt=3,
        historical_durations=historical,
    )
    print("2. SCHEDULER (LPT balanced tasks):")
    for t in tasks:
        print(f"   Shard {t.shard_index} (~{t.estimated_duration}s): {t.test_node_ids}")

    # 3. Coordinator - Normal parallel execution
    print("\n3. COORDINATOR (Parallel run):")
    cfg = RunnerConfig.from_env()
    coordinator = RunCoordinator(
        config=cfg,
        executor_fn=fake_docker_executor,
        on_log_batch=handle_log_batch,
        on_shard_complete=handle_shard_complete,
        flush_interval=0.3,
        batch_size=4,
    )
    results = coordinator.run(tasks)

    print("\n4. FINAL ORDERED RESULTS:")
    for res in results:
        print(
            f"   Shard {res.shard_index}: status={res.status}, "
            f"exit_code={res.exit_code}, duration={res.duration_seconds}s, "
            f"outcomes={len(res.outcomes)}"
        )

    # 5. Fault isolation check (Shard 1 crashes, Shards 0 & 2 still succeed)
    print("\n5. FAULT ISOLATION CHECK (Shard 1 throws RuntimeError):")
    faulty_coordinator = RunCoordinator(
        config=cfg,
        executor_fn=faulty_docker_executor,
        on_log_batch=handle_log_batch,
        on_shard_complete=handle_shard_complete,
    )
    faulty_results = faulty_coordinator.run(tasks)
    for res in faulty_results:
        print(
            f"   Shard {res.shard_index}: status={res.status}, "
            f"error={res.error_message}"
        )


if __name__ == "__main__":
    main()