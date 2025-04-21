from django.urls import path
from .views import ClusterCreateView, ClusterDeleteView, AdviserRunView

urlpatterns = [
    path('cluster/create/', ClusterCreateView.as_view()),
    path('cluster/delete/', ClusterDeleteView.as_view()),
    path('job/run/', AdviserRunView.as_view()),
]
