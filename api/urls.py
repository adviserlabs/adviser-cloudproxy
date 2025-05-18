from django.urls import path
from .views import (
    ClusterCreateView, ClusterDeleteView, AdviserRunView,
    AccessKeyView, AzureCredentialView, 
    ClusterView, ClusterStatusView, UserClusterView, UserClustersListView,
    OrgClustersView, OrgUserClustersView, ClusterAllocateView,
    JobView, JobStatusView, JobBucketView, JobAzureStorageView
)
from .views.health_view import HealthCheckView, AuthDebugView
from .views.auth_view import (
    AuthCheckView, LoginView, RefreshTokenView, RevokeRefreshTokenView
)
from .views.user_profile_view import (
    UserProfileView, UserProfileByIdView, GetUsersView
)
from .views.invite_view import InviteView
from .views.payment_view import OrganizationPaymentMethodView
from .views.job_view import UserJobsView, UserJobDetailView
from .views.signup_view import SignupView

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
    
    # Cluster endpoints - must be defined before the 'users/<str:user_id>' catch-all route
    path('v1/users/clusters/', UserClustersListView.as_view()),
    path('v1/users/clusters/<int:cluster_id>/', UserClusterView.as_view()),
    path('v1/users/cluster/allocate/', ClusterAllocateView.as_view()),
    
    # Job endpoints
    path('v1/users/jobs/', UserJobsView.as_view()),
    path('v1/users/jobs/<int:job_id>/', UserJobDetailView.as_view()),
    
    # User profile endpoints
    path('v1/user/profile/', UserProfileView.as_view()),
    path('v1/users/', GetUsersView.as_view()),
    path('v1/users/<str:user_id>/', UserProfileByIdView.as_view()),  # This catch-all route must come last
    
    # New endpoints to replace BACKEND_URL API calls
    path('v1/access-key/', AccessKeyView.as_view()),
    path('v1/get-azure-credential/', AzureCredentialView.as_view()),
    path('v1/clusters/', ClusterView.as_view()),
    path('v1/clusters/<int:cluster_id>/status/', ClusterStatusView.as_view()),
    path('v1/clusters/org/', OrgClustersView.as_view()),
    path('v1/clusters/org/<str:user_id>/', OrgUserClustersView.as_view()),
    path('v1/jobs/', JobView.as_view()),
    path('v1/jobs/<int:job_id>/status/', JobStatusView.as_view()),
    path('v1/jobs/<int:job_id>/bucket/', JobBucketView.as_view()),
    path('v1/jobs/<int:job_id>/azure-storage/', JobAzureStorageView.as_view()),
    
    # User invite endpoint
    path('v1/invite/', InviteView.as_view()),
    
    # Payment endpoints
    path('v1/payment/org/', OrganizationPaymentMethodView.as_view()),
    
    # Signup endpoint
    path('v1/signup/', SignupView.as_view()),
]
