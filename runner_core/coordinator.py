from __future__ import annotations
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed

import queue
import sys
import threading
import time

from runner_core.contracts import (RunnerConfig, ShardExecutorFn, ShardResult, ShardTask)

def _result_shard_ind_key(rez : ShardResult) -> int:
    return rez.shard_index

class RunCoordinator:
    def __init__(self, config : RunnerConfig, executor_fn : ShardExecutorFn, on_log_batch : Callable[[int, list[str]], None] | None = None, 
        on_shard_complete : Callable[[ShardResult], None] | None = None, flush_interval : float = 0.5, batch_size : int = 50) -> None:
        self.config = config
        self.executor_fn = executor_fn
        self.on_log_batch = on_log_batch
        self.on_shard_complete = on_shard_complete
        self.flush_interval = flush_interval
        self.batch_size = batch_size

        # Producer-Consumer channel
        self._log_queue: queue.Queue[tuple[int, str]] = queue.Queue()
        # Boolean flag
        self._stop_event = threading.Event()
        # Mutex
        self._results_lock = threading.Lock()

    def run(self, tasks : list[ShardTask]) -> list[ShardResult]:
        # Prevent calling ThreadPoolExecutor(max_workers = 0), which would throw an error
        if not tasks:
            return []
        
        # Reset the stopping signal to false, allowing the use of the RunCoordinator instance on successive runs
        self._stop_event.clear()
        results : list[ShardResult] = []

        # Starts one background thread dedicated to flush logs, ensuring the thread will never hang process shutdown if the main thread crashes unexpectedly
        flusher_thread = threading.Thread(target = self._log_flusher_loop, name = "shard-log-flusher", daemon = True)
        flusher_thread.start()

        try:
            # Guarantee that all shards start simultaneously
            with ThreadPoolExecutor(max_workers = len(tasks), thread_name_prefix = "shard-worker") as pool:
                # Schedule each task and immediately return a Future object
                futures = [pool.submit(self._execute_single_shard, t) for t in tasks]
                # Block the main thread until each shard finishes and retrieves its ShardResult
                for f in as_completed(futures):
                    shard_rez = f.result()
                    with self._results_lock:
                        results.append(shard_rez)
        finally:
            # Stop the flusher loop and wait up to 5 seconds for any remaining queued logs
            self._stop_event.set()
            flusher_thread.join(timeout = 5.0)
        
        # Sort the results ascending by their shard index
        results.sort(key = _result_shard_ind_key)
        return results

    def _execute_single_shard(self, task : ShardTask) -> ShardResult:
        # Whenever executor_fn reads a line from the stdout container, it pushes the line tagged into _log_queue tagged with its shard index
        def handle_log_line(line : str) -> None:
            self._log_queue.put((task.shard_index, line))
        
        start = time.monotonic()
        try:
            rez = self.executor_fn(task, self.config, handle_log_line)
        except Exception as e:
            elapsed_time = round(time.monotonic() - start, 3)
            error_text = f"{type(e).__name__}: {e}"
            self._log_queue.put((task.shard_index, f"[COORDINATOR ERROR] {error_text}\n"))
            # Convert the exception into a ShardResult
            rez = ShardResult(run_id = task.run_id, shard_index = task.shard_index, status = "ERROR", exit_code = None, duration_seconds = elapsed_time, error_message = error_text)

            # Notify the caller that the current shard has finished, without waiting for slower shards to complete
        if self.on_shard_complete is not None:
            self.on_shard_complete(rez)
            
        return rez

    def _log_flusher_loop(self) -> None:
        # Map incoming log lines per shard until either the batch size or flush interval is reached
        buffers : dict[int, list[str]] = defaultdict(list)
        last_flush = time.monotonic()

        # Keep draining until all workers stop and the queue is empty
        while not self._stop_event.is_set() or not self._log_queue.empty():
            try:
                shard_idx, get_line = self._log_queue.get(timeout = 0.1)
                buffers[shard_idx].append(get_line)
                self._log_queue.task_done()
            except queue.Empty:
                pass
            # Dispatch the buffered batches when hitting either the line cap or the time interval
            total = sum(len(line) for line in buffers.values())
            start = time.monotonic()
            if total >= self.batch_size or (total > 0 and (start - last_flush) >= self.flush_interval):
                self._flush_buffers(buffers)
                last_flush = start
        # Last flush for any leftover after the workers finish
        if any(buffers.values()):
            self._flush_buffers(buffers)
    

    def _flush_buffers(self, buffers : dict[int, list[str]]) -> None:
        # Pop, then dispatch each batch while isolating callback errors
        for shard_idx in list(buffers.keys()):
            get_lines = buffers.pop(shard_idx)
            if get_lines and self.on_log_batch is not None:
                try:
                    self.on_log_batch(shard_idx, get_lines)
                except Exception as e:
                    print(f"[shard-log-flusher] callback error on shard {shard_idx}: {e}", file = sys.stderr)