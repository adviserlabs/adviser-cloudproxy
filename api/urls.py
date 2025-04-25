from django.urls import path
from .views import ClusterCreateView, ClusterDeleteView, AdviserRunView
from .views.health_view import HealthCheckView
from .views.auth_view import AuthCheckView

urlpatterns = [
    path('v1/cluster/create/', ClusterCreateView.as_view()),
    path('v1/cluster/delete/<str:cluster_id>/', ClusterDeleteView.as_view()),
    path('v1/job/run/', AdviserRunView.as_view()),
    path('health/', HealthCheckView.as_view()),
    path('auth/', AuthCheckView.as_view()),
]
