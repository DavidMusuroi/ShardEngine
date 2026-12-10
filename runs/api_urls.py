from django.urls import path
from . import api
urlpatterns = [
    path("runs/", api.runs_list),
    path("runs/start/", api.start),
    path("runs/<str:run_id>/", api.run_detail),
    path("runs/<str:run_id>/logs/", api.run_logs),
    path("flaky/", api.flaky),
    path("tests/history/", api.test_history),
    path("stats/", api.stats),
]