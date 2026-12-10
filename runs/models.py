from django.db import models

# Create your models here.
class Run(models.Model):
    run_id=models.CharField(max_length=64, unique=True)
    status=models.CharField(max_length=10, default='QUEUED') #QUEUED/RUNNING/DONE/ERROR
    shard_cnt=models.PositiveSmallIntegerField()
    created_at=models.DateTimeField(auto_now_add=True)
    finished_at=models.DateTimeField(null=True, blank=True)
    total_seconds=models.FloatField(null=True, blank=True)
    def __str__(self):
        return f'{self.run_id} ({self.status})'

class Shard(models.Model):
    run=models.ForeignKey(Run,related_name='shards',on_delete=models.CASCADE)
    index=models.PositiveSmallIntegerField()
    status=models.CharField(max_length=12) #PASSED/FAILED/OOM_KILLED/TIMEOUT/ERROR
    exit_code=models.IntegerField(null=True)
    estimated_duration=models.FloatField(null=True)
    error_message=models.TextField(blank=True)
    duration=models.FloatField(null=True)

class TestResult(models.Model):
    shard=models.ForeignKey(Shard, related_name='results',on_delete=models.CASCADE)
    node_id=models.CharField(max_length=300,db_index=True)
    status=models.CharField(max_length=12) #PASSED/FAILED/ERROR/SKIPPED
    duration=models.FloatField()
    error_message=models.TextField(blank=True)

class LogChunk(models.Model):
    shard=models.ForeignKey(Shard, related_name='logs',on_delete=models.CASCADE)
    text=models.TextField()
    created_at=models.DateTimeField(auto_now_add=True)

class TestsStats(models.Model):
    node_id=models.CharField(max_length=300,unique=True)
    ewma_duration=models.FloatField()
    runs_count=models.PositiveIntegerField(default=0)
    fail_count=models.PositiveIntegerField(default=0)
