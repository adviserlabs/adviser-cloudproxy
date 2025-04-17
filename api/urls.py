from django.urls import path
from .views import UserListView, PostListView, ClusterCreateView, RunTaskView, ClusterDeleteView

urlpatterns = [
    path('users/', UserListView.as_view()),
    path('posts/', PostListView.as_view()),
    path('cluster/create/', ClusterCreateView.as_view()),
    path('run-task/', RunTaskView.as_view()),
    path('cluster/delete/', ClusterDeleteView.as_view()),
]