from django.urls import path
from . import views

app_name = "runs"

urlpatterns = [
    path("", views.runs_list_view, name="list"),
    path("runs/start/", views.start_run_view, name="start"),
    path("runs/<str:run_id>/", views.run_detail_view, name="detail"),
    path("flaky/", views.flaky_view, name="flaky"),
    path("stats/", views.stats_view, name="stats"),
]
