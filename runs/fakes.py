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