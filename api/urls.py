from django.urls import path
from .views import ClusterCreateView, ClusterDeleteView
#from .views.cluster_create_view import ClusterCreateView, ClusterDeleteView

urlpatterns = [
    path('cluster/create/', ClusterCreateView.as_view()),
    path('cluster/delete/', ClusterDeleteView.as_view()),
]
