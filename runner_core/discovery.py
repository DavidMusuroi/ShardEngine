# Stripping away the boilerplate, this file lists every test function it can find without running any of them,
# returning a clean Python list of test addresses and building an exact 'menu' of individual test IDs.

from __future__ import annotations
from pathlib import Path
import subprocess
import sys

def discover_tests(repo_path: str | Path) -> list[str]:
    # Convert a relative path into a canonical one
    target_directory = Path(repo_path).resolve()
    if not target_directory.is_dir():
        raise FileNotFoundError(f"The targeted repository {target_directory} does not exist")

    # Evaluates to the EXACT path of the Python binary currently running the script
    # Run pytest quietly as a module under the venv interpreter, stripping out metadata, formatting and other noise
    # Spawn the command using an active venv interpreter
    cmd = [sys.executable, "-m", "pytest", "--collect-only", "-q"]

    # set the working directory of the child process to the target repository
    # redirect both stdout and stderr from the terminal into rez
    # decode raw byte streams into UTF-8 Python str objects
    # stop subprocess.run from throwing an error when the exit code is != 0 as pytest uses non-zero exit codes
    rez = subprocess.run(cmd, cwd = target_directory, capture_output = True, text = True, check = False)

    # If no tests have been collected
    if rez.returncode == 5:
        return []

    if rez.returncode != 0:
        # Check if pytest printed Python tracebacks to stderr or stdout
        details = rez.stderr.strip() or rez.stdout.strip()
        raise RuntimeError(f"Test discovery failed (exit code {rez.returncode}):\n{details}")

    valid_test_addresses : list[str] = []
    for raw_line in rez.stdout.splitlines():
        get_line = raw_line.strip()
        # Every valid pytest node ID uses :: to separate the file name from the function name. 
        # Also added a safety guard in case the pytest output might contain something like "=== warnings summary ==="
        if "::" in get_line and not get_line.startswith("="):
            valid_test_addresses.append(get_line)

    return valid_test_addresses