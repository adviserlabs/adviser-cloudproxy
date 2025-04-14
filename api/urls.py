from django.urls import path
from .views import UserListView, PostListView

urlpatterns = [
    path('users/', UserListView.as_view()),
    path('posts/', PostListView.as_view()),
]