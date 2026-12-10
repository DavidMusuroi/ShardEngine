import functools
import logging
import threading
import uuid
from functools import partial
from django.db import connection
from django.utils import timezone
from runner_core.contracts import RunnerConfig
from runner_core.coordinator import RunCoordinator
from runner_core.discovery import discover_tests
from runner_core.docker_sandbox import execute_shard
from runner_core.scheduler import build_shard_tasks
from .models import LogChunk, Run, Shard, TestResult, TestsStats
log=logging.getLogger(__name__)
ALPHA=0.3
_db_lock=threading.Lock()

def get_historical_durations()->dict[str,float]:
    return {s.node_id: s.ewma_duration for s in TestsStats.objects.all()}

def update_test_stats(run:Run)->None:
    for r in TestResult.objects.filter(shard__run=run):
        if r.status not in ('PASSED','FAILED'):
            continue # nu reflecta  durata reala
        stats,created=TestsStats.objects.get_or_create(node_id=r.node_id,defaults={'ewma_duration':r.duration})
        if not created:
            stats.ewma_duration=ALPHA*r.duration+(1-ALPHA)*stats.ewma_duration
        stats.runs_count+=1
        if r.status=='FAILED':
            stats.fail_count+=1
        stats.save()
def _db_safe(fn):
    'lock pe scrieri + inchide conexiune threaduri dup callback'
    @functools.wraps(fn)
    def wrapper(*args,**kwargs):
        try:
            with _db_lock:
                return fn(*args,**kwargs)
            connection.close()
        except Exception:
            log.exception("Callback %s failed", fn.__name__)
            connection.close()
    return wrapper

@_db_safe
def _save_logs(shard_pks, shard_index, lines):
    LogChunk.objects.create(shard_id=shard_pks[shard_index], text="".join(lines))

@_db_safe
def _save_shard_result(shard_pks,result):
    pk=shard_pks[result.shard_index]
    Shard.objects.filter(pk=pk).update(
        status=result.status,
        exit_code=result.exit_code,
        duration=result.duration_seconds,
        error_message=result.error_message or "",
    )
    TestResult.objects.bulk_create([
        TestResult(
            shard_id=pk,
            node_id=o.node_id,
            status=o.status,
            duration=o.duration_seconds,
            error_message=o.error_message or "",
        )
        for o in result.outcomes
    ])


def _execute_run(run_pk,shard_cnt,repo_path,executor_fn):
        try:
            run=Run.objects.get(pk=run_pk)
            run.status='RUNNING'
            run.save(update_fields=['status'])

            config=RunnerConfig.from_env()
            nodes=discover_tests(repo_path)
            tasks=build_shard_tasks(
                run_id=run.run_id,
                address_list=nodes,
                shard_cnt=shard_cnt,
                historical_durations=get_historical_durations(),
            )
            shard_pks={
                t.shard_index: Shard.objects.create(
                    run=run,index=t.shard_index,status='RUNNING',
                    estimated_duration=t.estimated_duration,
                ).pk
                for t in tasks
            }
            
            coordinator = RunCoordinator(
                config=config,
                executor_fn=executor_fn,
                on_log_batch=partial(_save_logs, shard_pks),
                on_shard_complete=partial(_save_shard_result, shard_pks),
            )
            coordinator.run(tasks)

            run.status = "DONE"
            run.finished_at = timezone.now()
            run.total_seconds = (run.finished_at - run.created_at).total_seconds()
            run.save()
            update_test_stats(run)
            connection.close()
        except Exception:
            log.exception("Run %s failed", run_pk)
            Run.objects.filter(pk=run_pk).update(status="ERROR", finished_at=timezone.now())
            connection.close()

def start_run(shard_cnt=3,repo_path='sample_target_repo',executor_fn=execute_shard)->Run:
    run = Run.objects.create(run_id=uuid.uuid4().hex[:12], shard_cnt=shard_cnt)
    threading.Thread(
        target=_execute_run,
        args=(run.pk, shard_cnt, repo_path, executor_fn),
        daemon=True,
    ).start()
    return run


def detect_flaky_tests(last_n=10,min_runs=3):
    history={}
    qs=(TestResult.objects.filter(status__in=['PASSED','FAILED']).order_by('shard__run__created_at'))
    for r in qs:
        if r.node_id not in history:
            history[r.node_id]=[]
        history[r.node_id].append(r.status)
    flaky=[]
    for node_id, statuses in history.items():
        recent=statuses[-last_n:]
        if len(recent)<min_runs:
            continue
        if 'PASSED' in recent and 'FAILED' in recent:
            flips=0
            for i in range(len(recent)-1):
                if recent[i]!=recent[i+1]:
                    flips+=1
            flaky.append({
                    'node_id':node_id,
                    'runs':len(recent),
                    'fail_rate':round(recent.count('FAILED')/len(recent),2),
                    'flips':flips,
                })
    return sorted(flaky,key=lambda x: (-x['flips'],-x['fail_rate']))
