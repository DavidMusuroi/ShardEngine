import random
import uuid
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from runs.models import LogChunk, Run, Shard, TestResult, TestsStats
from runs.services import update_test_stats

# (node_id, durata de baza in secunde, probabilitate de esec)
#   0.0 = stabil | ~0.3 = flaky | 1.0 = stricat (pica mereu)
TESTS = [
    ("test_api.py::test_login", 0.8, 0.0),
    ("test_api.py::test_logout", 0.5, 0.0),
    ("test_api.py::test_refresh_token", 1.1, 0.0),
    ("test_api.py::test_rate_limit", 2.4, 0.30),
    ("test_db.py::test_connect", 0.6, 0.0),
    ("test_db.py::test_migrations", 4.2, 0.0),
    ("test_db.py::test_bulk_insert", 6.5, 0.0),
    ("test_db.py::test_sync", 3.1, 0.35),
    ("test_parser.py::test_valid_xml", 0.2, 0.0),
    ("test_parser.py::test_empty_file", 0.1, 0.0),
    ("test_parser.py::test_large_file", 8.0, 0.0),
    ("test_ui.py::test_render_home", 1.3, 0.0),
    ("test_ui.py::test_render_detail", 1.6, 0.0),
    ("test_ui.py::test_form_validation", 0.9, 0.0),
    ("test_ui.py::test_websocket_reconnect", 2.0, 0.25),
    ("test_utils.py::test_format_date", 0.1, 0.0),
    ("test_utils.py::test_slugify", 0.1, 0.0),
    ("test_export.py::test_export_csv", 2.8, 0.0),
    ("test_export.py::test_export_pdf", 5.0, 0.0),
    ("test_legacy.py::test_old_endpoint", 0.4, 1.0),
]


class Command(BaseCommand):
    help = "Populeaza baza de date cu rulari false (dezvoltare si demo)"

    def add_arguments(self, parser):
        parser.add_argument("--runs", type=int, default=15)
        parser.add_argument("--shards", type=int, default=3)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--reset", action="store_true",
                            help="sterge toate rularile si statisticile inainte")

    @transaction.atomic
    def handle(self, *args, **opts):
        rng = random.Random(opts["seed"])
        n_runs, n_shards = opts["runs"], opts["shards"]

        if opts["reset"]:
            Run.objects.all().delete()   # sterge in cascada shard-uri, rezultate, log-uri
            TestsStats.objects.all().delete()

        now = timezone.now()
        for i in range(n_runs):
            created = now - timedelta(hours=3 * (n_runs - i))
            run = Run.objects.create(
                run_id=uuid.uuid4().hex[:12], shard_cnt=n_shards, status="DONE"
            )

            # rezultatele fiecarui test din aceasta rulare
            outcomes = []
            for node_id, base, p_fail in TESTS:
                outcomes.append({
                    "node_id": node_id,
                    "base": base,
                    "duration": base * rng.uniform(0.85, 1.15),
                    "failed": rng.random() < p_fail,
                })

            # impartire greedy (cele mai lungi primele), dupa durata estimata
            outcomes.sort(key=lambda o: -o["base"])
            loads = [0.0] * n_shards
            buckets = [[] for _ in range(n_shards)]
            for o in outcomes:
                k = loads.index(min(loads))
                buckets[k].append(o)
                loads[k] += o["base"]

            shard_times = []
            for k, bucket in enumerate(buckets):
                real = sum(o["duration"] for o in bucket)
                est = sum(o["base"] for o in bucket)
                any_failed = any(o["failed"] for o in bucket)
                shard = Shard.objects.create(
                    run=run,
                    index=k,
                    status="FAILED" if any_failed else "PASSED",
                    exit_code=1 if any_failed else 0,
                    duration=round(real, 3),
                    estimated_duration=round(est, 3),
                    error_message="",
                )
                TestResult.objects.bulk_create([
                    TestResult(
                        shard=shard,
                        node_id=o["node_id"],
                        status="FAILED" if o["failed"] else "PASSED",
                        duration=round(o["duration"], 3),
                        error_message="AssertionError: assert False" if o["failed"] else "",
                    )
                    for o in bucket
                ])
                LogChunk.objects.create(
                    shard=shard,
                    text="".join(f"Running {o['node_id']}...\n" for o in bucket),
                )
                shard_times.append(real)

            total = max(shard_times)
            # created_at e auto_now_add, deci il suprascriem cu un update
            Run.objects.filter(pk=run.pk).update(
                created_at=created,
                finished_at=created + timedelta(seconds=total),
                total_seconds=round(total, 3),
            )
            run.refresh_from_db()
            update_test_stats(run)   # EWMA se construieste in ordine cronologica

        self.stdout.write(self.style.SUCCESS(
            f"Gata: {n_runs} rulari, {n_shards} shard-uri fiecare."
        ))