from sqlalchemy.orm.decl_api import RegistryType
from api.models import User, Cluster
from api.services import aws_service, azure_service
from api.utils.logger import StructuredLogger
from api.utils.name_generator import generate_name
from api.utils.status_constants import validate_cluster_status
from django.utils import timezone


class ClusterService:
    def __init__(self):
        pass

    def create_cluster(self, user_id, cloud, instance_type, region, setup, work_dir, stores, status="PENDING", num_nodes=1, nodeos_image_id=None, short_name=None):
        """Create a new cluster in the database"""
        # Validate the status
        try:
            validated_status = validate_cluster_status(status)
        except ValueError as e:
            raise Exception(f"Invalid cluster status: {str(e)}")

        try:
            # Get user with org_id
            user = User.objects.select_related('org').get(id=user_id)

            # Create cluster record using Django ORM (short_name will be generated after save)
            cluster = Cluster.objects.create(
                name='',  # Will be updated below
                cloud=cloud,
                org_id=user.org.id,
                status=validated_status,
                work_dir=work_dir,
                setup=setup,
                user_id=user_id,
                instance_type=instance_type,
                region=region,
                num_nodes=num_nodes,
                nodeos_image_id=nodeos_image_id,
                short_name='',  # Will be updated below
                created_at=timezone.now(),
                deleted_at=None,
                stores=stores,
            )

            # Generate short_name from cluster ID if not provided
            if short_name is None:
                short_name = generate_name(cluster.id)

            # Update cluster name and short_name based on org_id and id
            cluster.name = f'adviser-org-{user.org.id}-clst-{cluster.id}'
            cluster.short_name = short_name
            cluster.save()

            # Convert to dict for easier serialization
            return {
                "id": cluster.id,
                "name": cluster.name,
                "cloud": cluster.cloud,
                "org_id": cluster.org_id,
                "status": cluster.status,
                "work_dir": cluster.work_dir,
                "setup": cluster.setup,
                "user_id": cluster.user_id,
                "instance_type": cluster.instance_type,
                "region": cluster.region,
                "num_nodes": cluster.num_nodes or cluster.instance_count,
                "nodeos_image_id": cluster.nodeos_image_id,
                "short_name": cluster.short_name,
                "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None,
                "stores": cluster.stores,
            }
        except User.DoesNotExist:
            raise Exception("User not found")
        except Exception as e:
            raise Exception(f"Error creating cluster: {str(e)}")

    def update_cluster_status(self, logger: StructuredLogger, cluster_id: int, status: str):
        """Update cluster status in the database avoid errant undoing of DELETED status"""
        # Validate the current status first
        try:
            validated_status = validate_cluster_status(status)
        except ValueError as e:
            raise Exception(f"Invalid cluster status: {str(e)}")

        from django.db import transaction

        try:
            with transaction.atomic():
                # Get current cluster state for validation
                try:
                    current_cluster = Cluster.objects.select_for_update().get(id=cluster_id)
                except Cluster.DoesNotExist:
                    raise Exception(f"Cluster not found with ID: {cluster_id}")

                # Prevent overwriting DELETED status unless explicitly setting to DELETED
                if current_cluster.status == "DELETED" and validated_status != "DELETED":
                    logger.warning("Attempted to update status of DELETED cluster",
                                 current_status="DELETED",
                                 attempted_status=validated_status,
                                 operation="cluster_status_update_blocked")

                # Perform the status update
                if validated_status == "DELETED":
                    # Update with deleted_at timestamp
                    current_cluster.status = validated_status
                    current_cluster.deleted_at = timezone.now()
                else:
                    # Regular status update
                    current_cluster.status = validated_status

                current_cluster.save()

        except Exception as e:
            raise Exception(f"Error updating cluster status: {str(e)}")

    def get_cluster_by_id(self, cluster_id, user_id=None):
        """Get cluster by ID, optionally filtering by user_id"""
        try:
            if user_id:
                # Get cluster by ID for a specific user
                cluster = Cluster.objects.get(id=cluster_id, user_id=user_id)
            else:
                # Get cluster by ID without user filtering
                cluster = Cluster.objects.get(id=cluster_id)

        except Cluster.DoesNotExist:
            raise Exception(f"Cluster not found with ID: {cluster_id}")
        except Exception as e:
            raise Exception(f"Error getting cluster: {str(e)}")

        # Convert to dict for easier serialization
        return {
            "id": cluster.id,
            "name": cluster.name,
            "cloud": cluster.cloud,
            "org_id": cluster.org_id,
            "status": cluster.status,
            "work_dir": cluster.work_dir,
            "setup": cluster.setup,
            "user_id": cluster.user_id,
            "instance_type": cluster.instance_type,
            "region": cluster.region,
            "num_nodes": cluster.num_nodes or cluster.instance_count,
            "nodeos_image_id": cluster.nodeos_image_id,
            "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
            "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None,
            "stores": cluster.stores,
        }

    def get_clusters_for_user(self, user_id, include_deleted=False):
        """Get all clusters for a specific user"""
        try:
            # Get clusters for the user using Django ORM
            clusters = Cluster.objects.filter(user_id=user_id).order_by('-created_at')

            # Convert to list of dicts for easier serialization
            cluster_list = []
            for cluster in clusters:
                cluster_dict = {
                    "id": cluster.id,
                    "name": cluster.name,
                    "cloud": cluster.cloud,
                    "org_id": cluster.org_id,
                    "status": cluster.status,
                    "work_dir": cluster.work_dir,
                    "setup": cluster.setup,
                    "user_id": cluster.user_id,
                    "instance_type": cluster.instance_type,
                    "region": cluster.region,
                    "num_nodes": cluster.num_nodes or cluster.instance_count,
                    "nodeos_image_id": cluster.nodeos_image_id,
                    "short_name": cluster.short_name,
                    "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                    "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None,
                    "stores": cluster.stores,
                }
                cluster_list.append(cluster_dict)

            return cluster_list

        except Exception as e:
            raise Exception(f"Error getting clusters for user: {str(e)}")

    def get_clusters_for_org(self, user_id, include_deleted=False):
        """Get all clusters for a user's organization"""
        try:
            # First get the user's org_id using Django ORM
            user = User.objects.select_related('org').get(id=user_id)
            org_id = user.org.id

            # Build the query based on whether to include deleted clusters
            if include_deleted:
                clusters = Cluster.objects.filter(org_id=org_id).order_by('-created_at')
            else:
                from django.db.models import Q
                clusters = Cluster.objects.filter(
                    Q(org_id=org_id) &
                    (Q(deleted_at__isnull=True) | ~Q(status='DELETED'))
                ).order_by('-created_at')

            # Convert to list of dicts for easier serialization
            cluster_list = []
            for cluster in clusters:
                cluster_dict = {
                    "id": cluster.id,
                    "name": cluster.name,
                    "cloud": cluster.cloud,
                    "org_id": cluster.org_id,
                    "status": cluster.status,
                    "work_dir": cluster.work_dir,
                    "setup": cluster.setup,
                    "user_id": cluster.user_id,
                    "instance_type": cluster.instance_type,
                    "region": cluster.region,
                    "num_nodes": cluster.num_nodes or cluster.instance_count,
                    "nodeos_image_id": cluster.nodeos_image_id,
                    "short_name": cluster.short_name,
                    "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                    "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None,
                    "stores": cluster.stores,
                }
                cluster_list.append(cluster_dict)

            return cluster_list

        except User.DoesNotExist:
            raise Exception("User not found")
        except Exception as e:
            raise Exception(f"Error getting clusters for organization: {str(e)}")

    def get_clusters_for_org_user(self, admin_user_id, target_user_id, include_deleted=False):
        """Get all clusters for a specific user within the admin's organization"""
        try:
            # First verify the admin's org_id using Django ORM
            admin_user = User.objects.select_related('org').get(id=admin_user_id)
            admin_org_id = admin_user.org.id

            # Then verify the target user belongs to the same org
            target_user = User.objects.select_related('org').get(id=target_user_id)

            if target_user.org.id != admin_org_id:
                raise Exception("Target user is not in the same organization")

            # Build the query based on whether to include deleted clusters
            if include_deleted:
                clusters = Cluster.objects.filter(
                    user_id=target_user_id,
                    org_id=admin_org_id
                ).order_by('-created_at')
            else:
                from django.db.models import Q
                clusters = Cluster.objects.filter(
                    Q(user_id=target_user_id) & Q(org_id=admin_org_id) &
                    (Q(deleted_at__isnull=True) | ~Q(status='DELETED'))
                ).order_by('-created_at')

            # Convert to list of dicts for easier serialization
            cluster_list = []
            for cluster in clusters:
                cluster_dict = {
                    "id": cluster.id,
                    "name": cluster.name,
                    "cloud": cluster.cloud,
                    "org_id": cluster.org_id,
                    "status": cluster.status,
                    "work_dir": cluster.work_dir,
                    "setup": cluster.setup,
                    "user_id": cluster.user_id,
                    "instance_type": cluster.instance_type,
                    "region": cluster.region,
                    "num_nodes": cluster.num_nodes or cluster.instance_count,
                    "nodeos_image_id": cluster.nodeos_image_id,
                    "short_name": cluster.short_name,
                    "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                    "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None,
                    "stores": cluster.stores,
                }
                cluster_list.append(cluster_dict)

            return cluster_list

        except User.DoesNotExist as e:
            if "admin_user_id" in str(e):
                raise Exception("Admin user not found")
            else:
                raise Exception("Target user not found")
        except Exception as e:
            raise Exception(f"Error getting clusters for user in organization: {str(e)}")

    def allocate_cluster(self, user_id):
        """Find a READY cluster for the user and change its status to INUSE"""
        from django.db import transaction

        try:
            with transaction.atomic():
                # Use select_for_update() to acquire row-level lock on the cluster
                # This prevents race conditions where multiple requests try to allocate the same cluster
                cluster = Cluster.objects.select_for_update().filter(
                    user_id=user_id,
                    status='READY'
                ).order_by('-created_at').first()

                if not cluster:
                    return None

                # Update the cluster status to INUSE within the transaction
                cluster.status = 'INUSE'
                cluster.save()

            # Convert to dict for easier serialization
            return {
                "id": cluster.id,
                "name": cluster.name,
                "cloud": cluster.cloud,
                "org_id": cluster.org_id,
                "status": "INUSE",  # Use the new status
                "work_dir": cluster.work_dir,
                "setup": cluster.setup,
                "user_id": cluster.user_id,
                "instance_type": cluster.instance_type,
                "region": cluster.region,
                "num_nodes": cluster.num_nodes or cluster.instance_count,
                "nodeos_image_id": cluster.nodeos_image_id,
                "short_name": cluster.short_name,
                "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None,
                "stores": cluster.stores,
            }

        except Exception as e:
            raise Exception(f"Error allocating cluster: {str(e)}")

    def allocate_cluster_atomically(self, user_id, cloud, region, instance_type, stores):
        """
        Atomically find and lock a READY cluster that matches the specified criteria.

        This method uses database-level row locking to prevent race conditions where
        multiple jobs could be assigned to the same cluster simultaneously.

        Args:
            user_id: ID of the user requesting the cluster
            cloud: Cloud provider (e.g., 'aws', 'azure')
            region: Cloud region
            instance_type: Instance type specification
            stores: Adviser Stores and Cloud Storage URLs

        Returns:
            dict: Cluster information if found and successfully allocated, None otherwise

        Raises:
            Exception: If there's an error during allocation
        """
        from django.db import transaction

        try:
            with transaction.atomic():
                # Use select_for_update() to acquire row-level locks on matching clusters
                # This prevents other transactions from modifying these clusters until we commit
                cluster = Cluster.objects.select_for_update().filter(
                    user_id=user_id,
                    status='READY',
                    cloud=cloud,
                    region=region,
                    instance_type=instance_type,
                    stores=stores,
                ).order_by('-created_at').first()

                if not cluster:
                    return None

                # Update the cluster status to INUSE within the transaction
                cluster.status = 'INUSE'
                cluster.save()

                # Convert to dict for easier serialization
                return {
                    "id": cluster.id,
                    "name": cluster.name,
                    "cloud": cluster.cloud,
                    "org_id": cluster.org_id,
                    "status": "INUSE",
                    "work_dir": cluster.work_dir,
                    "setup": cluster.setup,
                    "user_id": cluster.user_id,
                    "instance_type": cluster.instance_type,
                    "region": cluster.region,
                    "num_nodes": cluster.num_nodes or cluster.instance_count,
                    "nodeos_image_id": cluster.nodeos_image_id,
                    "short_name": cluster.short_name,
                    "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                    "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None,
                    "stores": cluster.stores,
                }

        except Exception as e:
            raise Exception(f"Error atomically allocating cluster: {str(e)}")

    def get_cluster_by_id_for_org(self, cluster_id, org_id):
        """Get cluster by ID if it belongs to the user's organization"""
        try:
            # Get cluster by ID and org_id using Django ORM
            cluster = Cluster.objects.get(id=cluster_id, org_id=org_id)

            # Convert to dict for easier serialization
            return {
                "id": cluster.id,
                "name": cluster.name,
                "cloud": cluster.cloud,
                "org_id": cluster.org_id,
                "status": cluster.status,
                "work_dir": cluster.work_dir,
                "setup": cluster.setup,
                "user_id": cluster.user_id,
                "instance_type": cluster.instance_type,
                "region": cluster.region,
                "num_nodes": cluster.num_nodes or cluster.instance_count,
                "nodeos_image_id": cluster.nodeos_image_id,
                "short_name": cluster.short_name,
                "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None,
                "stores": cluster.stores,
            }

        except Cluster.DoesNotExist:
            raise Exception(f"Cluster not found with ID: {cluster_id}")
        except Exception as e:
            raise Exception(f"Error getting cluster: {str(e)}")

cluster_service = ClusterService()

def get_envs(logger: StructuredLogger, org, cloud: str, container_image_uri: str | None = None, registry_username: str | None = None, registry_password: str | None = None) -> dict[str, str]:
    envs: dict[str, str] = {}

    if cloud == "azure":
        credentials = azure_service.get_credentials(logger, org)
        envs["AZURE_CLIENT_ID"] = credentials["azureClientId"]
        envs["AZURE_CLIENT_SECRET"] = credentials["azureClientSecret"]
        envs["AZURE_TENANT_ID"] = credentials["azureTenantId"]
        envs["AZURE_SUBSCRIPTION_ID"] = credentials["azureSubscriptionId"]
        # This allows the API server to access clusters created with different Azure service principals
        envs["SKYPILOT_SKIP_CLOUD_IDENTITY_CHECK"] = "1"

    if cloud == "aws":
        credentials = aws_service.get_credentials(logger, org)
        envs["AWS_ACCESS_KEY_ID"] = credentials["accessKeyId"]
        envs["AWS_SECRET_ACCESS_KEY"] = credentials["secretAccessKey"]
        envs["AWS_SESSION_TOKEN"] = credentials["sessionToken"]

    if container_image_uri and registry_username and registry_password:
        envs["SKYPILOT_DOCKER_SERVER"] = get_registry_server(container_image_uri)
        envs["SKYPILOT_DOCKER_USERNAME"] = registry_username
        envs["SKYPILOT_DOCKER_PASSWORD"] = registry_password

    return envs

def get_registry_server(container_image_uri: str) -> str:
    # Extract registry server from URI (e.g., "docker.io/ubuntu:22.04" -> "docker.io")
    # or "my-registry.com/my-image:latest" -> "my-registry.com"
    if "/" in container_image_uri:
        return container_image_uri.split("/")[0]
    return ""
