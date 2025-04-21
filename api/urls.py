from django.urls import path
from .views import ClusterCreateView, ClusterDeleteView, AdviserRunView
from .views.health_view import HealthCheckView

urlpatterns = [
    path('v1/cluster/create/', ClusterCreateView.as_view()),
    path('v1/cluster/delete/', ClusterDeleteView.as_view()),
    path('v1/job/run/', AdviserRunView.as_view()),
    path('health/', HealthCheckView.as_view()),
]
