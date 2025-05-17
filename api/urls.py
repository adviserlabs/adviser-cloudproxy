from django.urls import path
from .views import (
    ClusterCreateView, ClusterDeleteView, AdviserRunView,
    AccessKeyView, AzureCredentialView, 
    ClusterView, ClusterStatusView, UserClusterView, UserClustersListView,
    JobView, JobStatusView, JobBucketView, JobAzureStorageView
)
from .views.health_view import HealthCheckView, AuthDebugView
from .views.auth_view import (
    AuthCheckView, LoginView, RefreshTokenView, RevokeRefreshTokenView
)
from .views.user_profile_view import (
    UserProfileView, UserProfileByIdView, GetUsersView
)

urlpatterns = [
    # Original endpoints
    path('v1/cluster/create/', ClusterCreateView.as_view()),
    path('v1/cluster/delete/<str:cluster_id>/', ClusterDeleteView.as_view()),
    path('v1/job/run/', AdviserRunView.as_view()),
    path('health/', HealthCheckView.as_view()),
    path('auth/', AuthCheckView.as_view()),
    path('auth-debug/', AuthDebugView.as_view()),
    
    # Authentication endpoints
    path('v1/login/', LoginView.as_view()),
    path('v1/refresh-token/', RefreshTokenView.as_view()),
    path('v1/revoke-refresh-token/', RevokeRefreshTokenView.as_view()),
    
    # User profile endpoints
    path('v1/user/profile/', UserProfileView.as_view()),
    path('v1/users/<str:user_id>/', UserProfileByIdView.as_view()),
    path('v1/users/', GetUsersView.as_view()),
    
    # New endpoints to replace BACKEND_URL API calls
    path('v1/access-key/', AccessKeyView.as_view()),
    path('v1/get-azure-credential/', AzureCredentialView.as_view()),
    path('v1/clusters/', ClusterView.as_view()),
    path('v1/clusters/<int:cluster_id>/status/', ClusterStatusView.as_view()),
    path('v1/users/clusters/', UserClustersListView.as_view()),
    path('v1/users/clusters/<int:cluster_id>/', UserClusterView.as_view()),
    path('v1/jobs/', JobView.as_view()),
    path('v1/jobs/<int:job_id>/status/', JobStatusView.as_view()),
    path('v1/jobs/<int:job_id>/bucket/', JobBucketView.as_view()),
    path('v1/jobs/<int:job_id>/azure-storage/', JobAzureStorageView.as_view()),
]
