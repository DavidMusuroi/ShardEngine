from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from .fakes import fake_docker_executor
from .models import LogChunk, Run, TestResult, TestsStats
from .services import detect_flaky_tests, start_run


@require_GET
def runs_list_view(request):
    status_filter = request.GET.get("status", "").strip().upper()
    query = request.GET.get("q", "").strip()

    qs = Run.objects.annotate(
        total_tests=Count("shards__results"),
        failed_tests=Count(
            "shards__results",
            filter=Q(shards__results__status__in=["FAILED", "ERROR"]),
        ),
    ).order_by("-created_at")

    if status_filter in {"QUEUED", "RUNNING", "DONE", "ERROR"}:
        qs = qs.filter(status=status_filter)
    else:
        status_filter = ""

    if query:
        qs = qs.filter(run_id__icontains=query)

    paginator = Paginator(qs, 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "runs/runs_list.html",
        {
            "page_obj": page_obj,
            "status_filter": status_filter,
            "query": query,
            "statuses": ["QUEUED", "RUNNING", "DONE", "ERROR"],
        },
    )


@require_POST
def start_run_view(request):
    try:
        shard_cnt = int(request.POST.get("shard_cnt", 3))
    except (ValueError, TypeError):
        messages.error(request, "Shard count must be an integer between 1 and 16.")
        return redirect("runs:list")

    if not 1 <= shard_cnt <= 16:
        messages.error(request, "Shard count must be between 1 and 16.")
        return redirect("runs:list")

    kwargs = {}
    if request.POST.get("fake") == "on":
        kwargs["executor_fn"] = fake_docker_executor

    run = start_run(shard_cnt=shard_cnt, **kwargs)
    return redirect("runs:detail", run_id=run.run_id)


@require_GET
def run_detail_view(request, run_id):
    run = get_object_or_404(Run, run_id=run_id)
    shards = list(run.shards.order_by("index").prefetch_related("results"))

    shard_chart_data = [
        {
            "label": f"Shard {s.index}",
            "estimated": round(s.estimated_duration or 0.0, 3),
            "actual": round(s.duration or 0.0, 3),
        }
        for s in shards
    ]

    raw_logs = list(
        LogChunk.objects.filter(shard__run=run)
        .select_related("shard")
        .order_by("id")
    )
    last_log_id = raw_logs[-1].id if raw_logs else 0
    logs = [
        {
            "shard_index": c.shard.index,
            "text": c.text if c.text.endswith("\n") else f"{c.text}\n",
        }
        for c in raw_logs
    ]

    return render(
        request,
        "runs/run_detail.html",
        {
            "run": run,
            "shards": shards,
            "shard_chart_data": shard_chart_data,
            "logs": logs,
            "last_log_id": last_log_id,
        },
    )


@require_GET
def flaky_view(request):
    flaky_tests = detect_flaky_tests()
    all_tests = list(
        TestsStats.objects.order_by("node_id").values_list("node_id", flat=True)
    )
    if not all_tests:
        all_tests = list(
            TestResult.objects.order_by("node_id")
            .values_list("node_id", flat=True)
            .distinct()
        )

    selected_node_id = request.GET.get("node_id", "").strip()
    if not selected_node_id:
        if flaky_tests:
            selected_node_id = flaky_tests[0]["node_id"]
        elif all_tests:
            selected_node_id = all_tests[0]

    return render(
        request,
        "runs/flaky.html",
        {
            "flaky_tests": flaky_tests,
            "all_tests": all_tests,
            "selected_node_id": selected_node_id,
        },
    )


@require_GET
def stats_view(request):
    runs = list(
        Run.objects.filter(status="DONE")
        .annotate(
            total_tests=Count("shards__results"),
            failed_tests=Count(
                "shards__results",
                filter=Q(shards__results__status__in=["FAILED", "ERROR"]),
            ),
        )
        .order_by("created_at")
    )

    total_runs = len(runs)
    clean_runs = sum(1 for r in runs if r.failed_tests == 0)
    success_rate = round((clean_runs / total_runs) * 100, 1) if total_runs else 0.0
    durations = [r.total_seconds for r in runs if r.total_seconds is not None]
    avg_duration = round(sum(durations) / len(durations), 2) if durations else 0.0
    total_tests = sum(r.total_tests for r in runs)

    chart_data = {
        "labels": [r.run_id for r in runs],
        "durations": [round(r.total_seconds or 0.0, 2) for r in runs],
        "passed": [max(0, r.total_tests - r.failed_tests) for r in runs],
        "failed": [r.failed_tests for r in runs],
        "pass_rates": [
            round(((r.total_tests - r.failed_tests) / r.total_tests) * 100, 1)
            if r.total_tests
            else 0.0
            for r in runs
        ],
    }

    return render(
        request,
        "runs/stats.html",
        {
            "total_runs": total_runs,
            "success_rate": success_rate,
            "avg_duration": avg_duration,
            "total_tests": total_tests,
            "chart_data": chart_data,
        },
    )
