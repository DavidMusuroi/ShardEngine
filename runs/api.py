import json
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .fakes import fake_docker_executor
from .models import LogChunk, Run, TestResult
from .services import detect_flaky_tests, start_run

def _run_summary(run):
    return{
        'run_id':run.run_id,
        'status':run.status,
        'shard_cnt':run.shard_cnt,
        'created_at':run.created_at.isoformat(),
        'finished_at':run.finished_at.isoformat() if run.finished_at else None,
        'total_seconds':run.total_seconds,
    }

@require_GET
def runs_list(request):
    runs=Run.objects.order_by('-created_at')[:50]
    return JsonResponse({'runs':[_run_summary(r)for r in runs]})

@require_GET
def run_detail(request,run_id):
    run=get_object_or_404(Run,run_id=run_id)
    shards=[]
    for shard in run.shards.order_by('index').prefetch_related('results'):
        shards.append({
            'index':shard.index,
            'status':shard.status,
            'exit_code':shard.exit_code,
            'duration':shard.duration,
            'estimated_duration':shard.estimated_duration,
            'error_message':shard.error_message,
            'results':[
                {
                'node_id':t.node_id,
                'status':t.status,
                'duration':t.duration,
                'error_message':t.error_message,
                }
            for t in shard.results.all()
            ],
        })
    data=_run_summary(run)
    data['shards']=shards   
    return JsonResponse(data)

@require_GET
def run_logs(request,run_id):
    run=get_object_or_404(Run,run_id=run_id)
    try:
        after=int(request.GET.get('after',0))
    except ValueError:
        return JsonResponse({'error': 'after must be an integer'}, status=400)
    chunks=(LogChunk.objects.filter(shard__run=run,id__gt=after).select_related('shard').order_by('id'))
    logs=[{'id':c.id,'shard_index':c.shard.index,'text':c.text}for c in chunks]
    return JsonResponse({
        'status':run.status,
        'logs':logs,
        'last_id':logs[-1]['id'] if logs else after,
    })
@csrf_exempt
@require_POST
def start(requests):
    try:
        body=json.loads(requests.body or '{}')
        shard_cnt=int(body.get('shard_cnt',3))
    except (json.JSONDecodeError,ValueError,TypeError):
        return JsonResponse({'error':'invalid body'},status=400)
    if not 1<=shard_cnt<=16:
        return JsonResponse({'error':'shard_cnt must be betweeen 1 and 16'},status=400)
    kwargs={}
    if body.get('fake'):
        kwargs['executor_fn']=fake_docker_executor
    run=start_run(shard_cnt,**kwargs)
    return JsonResponse({'run_id':run.run_id,'status':run.status},status=201)

@require_GET
def flaky(requests):
    return JsonResponse({'flaky':detect_flaky_tests()}) 

@require_GET
def test_history(request):
    node_id=request.GET.get('node_id')
    if not node_id:
        return JsonResponse({'error':'node_id is required'},status=400)
    results=(TestResult.objects.filter(node_id=node_id).select_related('shard__run').order_by('shard__run__created_at'))
    return JsonResponse({
        'node_id':node_id,
        'history':[
            {
                'run_id':r.shard.run.run_id,
                'created_at':r.shard.run.created_at.isoformat(),
                'status':r.status,
                'duration':r.duration,
            }
            for r in results
        ],
    })

@require_GET
def stats(request):
    runs = (Run.objects.filter(status="DONE")
            .annotate(
                total_tests=Count("shards__results"),
                failed_tests=Count("shards__results",
                                   filter=Q(shards__results__status="FAILED")),
            )
            .order_by("created_at"))
    items = [
        {
            "run_id": r.run_id,
            "created_at": r.created_at.isoformat(),
            "total_seconds": r.total_seconds,
            "total_tests": r.total_tests,
            "failed_tests": r.failed_tests,
        }
        for r in runs
    ]
    clean = sum(1 for i in items if i["failed_tests"] == 0)
    return JsonResponse({
        "runs": items,
        "success_rate": round(clean / len(items), 2) if items else None,
    })