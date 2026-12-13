from django.test import TestCase
from django.urls import reverse

from .models import LogChunk, Run, Shard, TestResult, TestsStats


class DashboardViewsTests(TestCase):
    def setUp(self):
        self.run = Run.objects.create(
            run_id="run-001",
            status="DONE",
            shard_cnt=2,
            total_seconds=4.5,
        )
        self.shard0 = Shard.objects.create(
            run=self.run,
            index=0,
            status="PASSED",
            exit_code=0,
            estimated_duration=2.0,
            duration=2.1,
        )
        self.shard1 = Shard.objects.create(
            run=self.run,
            index=1,
            status="FAILED",
            exit_code=1,
            estimated_duration=2.2,
            duration=2.4,
            error_message="1 failed",
        )
        TestResult.objects.create(
            shard=self.shard0,
            node_id="test_fast.py::test_ok",
            status="PASSED",
            duration=0.5,
        )
        TestResult.objects.create(
            shard=self.shard1,
            node_id="test_fail.py::test_bad",
            status="FAILED",
            duration=1.1,
            error_message="AssertionError: expected 1 == 2",
        )
        LogChunk.objects.create(shard=self.shard0, text="test_ok PASSED\n")
        TestsStats.objects.create(
            node_id="test_fast.py::test_ok",
            ewma_duration=0.5,
            runs_count=1,
            fail_count=0,
        )

    def test_runs_list_and_filters(self):
        resp = self.client.get(reverse("runs:list"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "run-001")

        resp_filtered = self.client.get(reverse("runs:list"), {"status": "RUNNING"})
        self.assertEqual(resp_filtered.status_code, 200)
        self.assertNotContains(resp_filtered, "run-001")

        resp_search = self.client.get(reverse("runs:list"), {"q": "001"})
        self.assertEqual(resp_search.status_code, 200)
        self.assertContains(resp_search, "run-001")

    def test_start_run_validation(self):
        resp = self.client.post(reverse("runs:start"), {"shard_cnt": "99"})
        self.assertRedirects(resp, reverse("runs:list"))

    def test_run_detail_renders_shards_tests_and_logs(self):
        resp = self.client.get(reverse("runs:detail", args=["run-001"]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Shard 0")
        self.assertContains(resp, "test_fail.py::test_bad")
        self.assertContains(resp, "test_ok PASSED")
        self.assertContains(resp, "shard-chart-data")

    def test_flaky_page_renders(self):
        resp = self.client.get(reverse("runs:flaky"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "test_fast.py::test_ok")

    def test_stats_page_renders(self):
        resp = self.client.get(reverse("runs:stats"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "stats-chart-data")
        self.assertContains(resp, "4.5")
