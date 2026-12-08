# If we were to blindly split the test list, one container could end up with the slowest tests and another with the fastest ones.
# In order to avoid this, we use the greedy Longest Processing Time First (LPT) algorithm backed by a min-heap (heapq) as follows :

# 1) We attach an estimated duration to each test (from previous run history or a default of 1 second on the very first run)
# 2) Then, we continue by sorting them in descending order by duration (from slowest time to fastest time)
# 3) We then create n shards in a min-heap, ordered by their total accumulated time
# 4) Finally, we take the remaining tests one by one (starting with the slowest) and always place them into the shard that currently has the lowest total accumulated time

from __future__ import annotations
import heapq
from runner_core.contracts import ShardTask

# Used for sorting
def _duration_descending_key(item : tuple[float, str]) -> tuple[float, str]:
    # By adding a '-', the longest tests become the smallest negative numbers and become 1st in the list
    return (-item[0], item[1])

# Used to reorder the shards ascending using their index
def _shard_index_key(item : tuple[float, int, list[str]]) -> int:
    return item[1]

def build_shard_tasks(run_id : str, address_list : list[str], shard_cnt : int, historical_durations : dict[str, float] | None = None, default_duration : float = 1.0) -> list[ShardTask]:
    if shard_cnt < 1:
        raise ValueError("The shard count must be at least 1!")

    # Exit code 5 from pytest
    if not address_list:
        return []
    
    durations = historical_durations or {}
    # Cap the number of shards to the actual number of tests
    effective_shards = min(shard_cnt, len(address_list))
    weighted_tests : list[tuple[float, str]] = []

    # Longest Processing Time (LPT) Algorithm

    for find_id in address_list:
        # Look up the test's past duration
        estimated = durations.get(find_id, default_duration)
        # Guard against corrupted metrics
        if estimated <= 0:
            estimated = default_duration
        weighted_tests.append((estimated, find_id))

    # Sort tests from longest to shortest
    weighted_tests.sort(key = _duration_descending_key)

    heap : list[tuple[float, int, list[str]]] = [(0.0, ind, []) for ind in range(effective_shards)]
    heapq.heapify(heap)

    # Greedy
    for duration, find_id in weighted_tests:
        crt_total, shard_ind, assigned_tests = heapq.heappop(heap)
        assigned_tests.append(find_id)
        # Push the shard into the heap with its updated total duration
        heapq.heappush(heap, (crt_total + duration, shard_ind, assigned_tests))
    
    # Unpack the heap into ShardTask objects ordered by the shard index
    tasks : list[ShardTask] = []
    for total_duration, shard_ind, assigned_tests in sorted(heap, key = _shard_index_key):
        tasks.append(ShardTask(run_id = run_id, shard_index = shard_ind, test_node_ids = assigned_tests, estimated_duration = round(total_duration, 3)))
    
    return tasks