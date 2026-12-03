from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from runner_core.contracts import RunnerConfig, ShardResult, ShardTask
from runner_core.docker_sandbox import execute_shard

SHARD_SUITES = [
    ["test_fast.py::test_addition", "test_fail.py::test_intentional_failure"],
    ["test_slow.py::test_heavy_computation"],
    ["test_oom.py::test_exceed_memory_limit"],
    ["test_timeout.py::test_infinite_hang"],
]

def main () -> None:
    config = replace(RunnerConfig.from_env(), shard_timeout=5, mem_limit = "256m")
    tasks = [
        ShardTask(run_id="manual01", shard_index=idx, test_node_ids=tests)
        for idx, tests in enumerate(SHARD_SUITES)
    ]

    def run_shard (task: ShardTask) -> ShardResult:
        return execute_shard(task, config, on_log_line= lambda line: print(f"[Shard {task.shard_index}] {line}"))

    print("Starting 4 isolated containers in parallel...\n")
    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        results = list(pool.map(run_shard, tasks))

    print("--> FINAL RESULTS:")

    for result in results:
        print(f"Shard {result.shard_index} -> status={result.status} | "
            f"exit_code={result.exit_code} | duration={result.duration_seconds}s | err={result.error_message}")
        for out in result.outcomes:
            print(f"    * {out.node_id}: {out.status} ({out.duration_seconds}s) -> {out.error_message}")


if __name__ == "__main__":
    main()
    print("OK")