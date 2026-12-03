import os
import threading
import time

import docker
from docker.errors import APIError, DockerException, ImageNotFound, NotFound

from runner_core.contracts import ShardResult
from runner_core.junit_parser import parse_junit_xml


def execute_shard(task, config, on_log_line=None):
   # Run a ShardTask inside an isolatedephemeral Docker container
    start_time = time.monotonic()

    if not task.test_node_ids:
        return ShardResult(task.run_id, task.shard_index, "PASSED", 0, 0.0, [])

    os.makedirs(config.local_artifacts_path, exist_ok=True)
    xml_name = f"shard_{task.run_id}_{task.shard_index}.xml"
    local_xml = os.path.join(config.local_artifacts_path, xml_name)
    if os.path.exists(local_xml):
        os.remove(local_xml)

    client = None
    container = None
    timed_out = threading.Event()
    timer = None

    def kill_container():
        timed_out.set()
        if container:
            try:
                container.kill()
            except (NotFound, APIError):
                pass

    try:
        client = docker.from_env()

        volumes = {
            config.host_repo_path: {"bind": "/workspace", "mode": "ro"},
            config.host_artifacts_path: {"bind": "/artifacts", "mode": "rw"},
        }
        env = {"HOME": "/tmp", "PYTHONDONTWRITEBYTECODE": "1"}
        if config.host_deps_path:
            volumes[config.host_deps_path] = {"bind": "/deps", "mode": "ro"}
            env["PYTHONPATH"] = "/deps"

        user = f"{os.getuid()}:{os.getgid()}" if hasattr(os, "getuid") else None

        container = client.containers.run(
            image=config.image_name,
            command=[
                "pytest",
                *task.test_node_ids,
                f"--junitxml=/artifacts/{xml_name}",
                "-o",
                "cache_dir=/tmp/.pytest_cache",
            ],
            name=f"shard-{task.run_id}-{task.shard_index}",
            user=user,
            detach=True,
            network_mode="none",
            read_only=True,
            tmpfs={"/tmp": "size=64m"},
            mem_limit=config.mem_limit,
            memswap_limit=config.mem_limit,
            nano_cpus=config.nano_cpus,
            working_dir="/workspace",
            environment=env,
            volumes=volumes,
        )

        timer = threading.Timer(config.shard_timeout, kill_container)
        timer.start()

        # Stream logs line by line
        buffer = ""
        for chunk in container.logs(stream=True, follow=True):
            buffer += chunk.decode("utf-8", errors="replace")
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                if on_log_line:
                    on_log_line(line.rstrip("\r"))
        if buffer and on_log_line:
            on_log_line(buffer.rstrip("\r"))

        exit_code = container.wait().get("StatusCode", -1)
        duration = round(time.monotonic() - start_time, 3)
        outcomes = parse_junit_xml(local_xml)

        if timed_out.is_set():
            status, err = "TIMEOUT", f"Shard exceeded timeout of {config.shard_timeout}s"
        elif exit_code == 137:
            status, err = "OOM_KILLED", f"Container killed (OOM) - exceeded {config.mem_limit}"
        elif exit_code == 0:
            status, err = "PASSED", None
        elif exit_code == 1:
            status, err = "FAILED", None
        else:
            status, err = "ERROR", f"Pytest exited with code {exit_code}"

        return ShardResult(task.run_id, task.shard_index, status, exit_code, duration, outcomes, err)

    except ImageNotFound:
        duration = round(time.monotonic() - start_time, 3)
        err = f"Image '{config.image_name}' not found. Build it with Dockerfile.runner."
        return ShardResult(task.run_id, task.shard_index, "ERROR", None, duration, [], err)

    except DockerException as exc:
        duration = round(time.monotonic() - start_time, 3)
        return ShardResult(task.run_id, task.shard_index, "ERROR", None, duration, [], str(exc))

    finally:
        if timer:
            timer.cancel()
        if container:
            try:
                container.remove(force=True)
            except (NotFound, APIError):
                pass
        if client:
            client.close()