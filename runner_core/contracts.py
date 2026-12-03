from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import os


@dataclass(frozen=True)
class RunnerConfig:
    # thread-safe runner configuration loaded from environment variables

    host_repo_path: str
    host_artifacts_path: str
    local_artifacts_path: str
    host_deps_path: str | None = None
    image_name: str = "runner-base:latest"
    shard_timeout: int = 30
    mem_limit: str = "256m"
    nano_cpus: int = 500_000_000  # 0.5 CPU per container

    @classmethod
    def from_env(cls) -> RunnerConfig:
        base_dir = os.getcwd()
        default_artifacts = os.path.join(base_dir, "artifacts")
        return cls(
            host_repo_path=os.environ.get("HOST_REPOS_DIR", os.path.join(base_dir, "sample_target_repo")),
            host_artifacts_path=os.environ.get("HOST_ARTIFACTS_DIR", default_artifacts),
            local_artifacts_path=os.environ.get("LOCAL_ARTIFACTS_DIR", default_artifacts),
            host_deps_path=os.environ.get("HOST_DEPS_DIR") or None,
            image_name=os.environ.get("RUNNER_IMAGE", "runner-base:latest"),
            shard_timeout=int(os.environ.get("SHARD_TIMEOUT", "30")),
            mem_limit=os.environ.get("SHARD_MEM_LIMIT", "256m"),
            nano_cpus=int(os.environ.get("SHARD_NANO_CPUS", "500000000")),
        )


@dataclass
class ShardTask:
    """Unit of work dispatched by the scheduler to a single Docker container."""

    run_id: str
    shard_index: int
    test_node_ids: list[str]
    estimated_duration: float = 0.0


@dataclass
class TestCaseOutcome:
    """Single test result parsed from a JUnit XML report."""

    node_id: str
    status: str  # "PASSED", "FAILED", "ERROR", "SKIPPED"
    duration_seconds: float
    error_message: str | None = None


@dataclass
class ShardResult:
    # container execution
    run_id: str
    shard_index: int
    status: str  # "PASSED", "FAILED", "TIMEOUT", "OOM_KILLED", "ERROR"
    exit_code: int | None
    duration_seconds: float
    outcomes: list[TestCaseOutcome] = field(default_factory=list)
    error_message: str | None = None


# Function signature expected by coordinator.py
ShardExecutorFn = Callable[[ShardTask, RunnerConfig, Callable[[str], None] | None], ShardResult]