from .utils.check_activated_account import check_activated_account
from .views.access_key_view import AccessKeyView
from .views.adviser_run_views import AdviserRunView
from .views.auth_view import AuthCheckView, LoginView, RefreshTokenView, RevokeRefreshTokenView
from .views.azure_credential_view import AzureCredentialView
from .views.cli_check_view import CliCheckView
from .views.cluster_allocate_view import ClusterAllocateView
from .views.cluster_create_views import ClusterCreateView
from .views.cluster_delete_views import ClusterDeleteView
from .views.cluster_status_view import ClusterStatusView
from .views.cluster_view import ClusterView
from .views.health_view import HealthCheckView, AuthDebugView
from .views.invite_view import InviteView
from .views.job_view import JobView, JobStatusView, JobBucketView, JobAzureStorageView
from .views.job_view import UserJobsView, UserJobDetailView
from .views.org_clusters_view import OrgClustersView
from .views.org_user_clusters_view import OrgUserClustersView
from .views.payment_view import OrganizationPaymentMethodView
from .views.signup_view import SignupView
from .views.store_view import StoreView
from .views.user_cluster_view import UserClusterView
from .views.user_clusters_list_view import UserClustersListView
from .views.user_profile_view import UserProfileView, UserProfileByIdView, GetUsersView
from django.urls import path


urlpatterns = [
    # Original endpoints
    path('v1/cluster/create/', ClusterCreateView.as_view()),
    path('v1/cluster/delete/<str:cluster_id>/', ClusterDeleteView.as_view()), # DEPRECATED
    path('v1/job/run/', AdviserRunView.as_view()),
    path('health/', HealthCheckView.as_view()),
    path('auth/', AuthCheckView.as_view()),
    path('auth-debug/', AuthDebugView.as_view()),
    path('v1/cli-check/', CliCheckView.as_view()),

    # Authentication endpoints
    path('v1/login/', LoginView.as_view()),
    path('v1/refresh-token/', RefreshTokenView.as_view()),
    path('v1/revoke-refresh-token/', RevokeRefreshTokenView.as_view()),

    # Cluster endpoints with account activation check - must be defined before the 'users/<str:user_id>' catch-all route
    path('v1/users/clusters/', check_activated_account(UserClustersListView.as_view())),
    path('v1/users/clusters/<int:cluster_id>/', check_activated_account(UserClusterView.as_view())),
    path('v1/users/cluster/allocate/', check_activated_account(ClusterAllocateView.as_view())),

    # Job endpoints with account activation check
    path('v1/users/jobs/', check_activated_account(UserJobsView.as_view())),
    path('v1/users/jobs/<int:job_id>/', check_activated_account(UserJobDetailView.as_view())),

    # User profile endpoints
    path('v1/user/profile/', UserProfileView.as_view()),
    path('v1/users/', GetUsersView.as_view()),
    path('v1/users/<str:user_id>/', UserProfileByIdView.as_view()),  # This catch-all route must come last

    path('v1/access-key/', check_activated_account(AccessKeyView.as_view())),
    path('v1/get-azure-credential/', check_activated_account(AzureCredentialView.as_view())),
    path('v1/clusters/<int:cluster_id>/status/', check_activated_account(ClusterStatusView.as_view())),
    path('v1/clusters/org/', check_activated_account(OrgClustersView.as_view())),
    path('v1/clusters/org/<str:user_id>/', check_activated_account(OrgUserClustersView.as_view())),
    path('v1/jobs/', check_activated_account(JobView.as_view())),
    path('v1/jobs/<int:job_id>/status/', check_activated_account(JobStatusView.as_view())),
    path('v1/jobs/<int:job_id>/bucket/', check_activated_account(JobBucketView.as_view())),
    path('v1/jobs/<int:job_id>/azure-storage/', check_activated_account(JobAzureStorageView.as_view())),

    # User invite endpoint with account activation check
    path('v1/invite/', check_activated_account(InviteView.as_view())),

    # Payment endpoints with account activation check
    path('v1/payment/org/', check_activated_account(OrganizationPaymentMethodView.as_view())),

    # Cluster endpoints
    path('v1/cluster/<int:id>/', check_activated_account(ClusterView.as_view())),

    # Signup endpoint
    path('v1/signup/', SignupView.as_view()),

    # Store endpoint
    path('v1/store/', check_activated_account(StoreView.as_view())),
]
