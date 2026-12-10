from django.contrib import admin

# Register your models here.
from django.contrib import admin
from .models import Run, Shard, TestResult, LogChunk, TestsStats

admin.site.register([Run, Shard, TestResult, LogChunk, TestsStats])