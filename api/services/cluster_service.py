import os
from datetime import datetime
from django.utils import timezone
from ..models import User, Cluster, Organization
from ..utils.name_generator import generate_random_name
from ..utils.status_constants import validate_cluster_status

class ClusterService:
    def __init__(self):
        pass

    def create_cluster(self, user_id, cloud, instance_type, region, setup, work_dir, status="PENDING", instance_count=1, image_id=None, short_name=None):
        """Create a new cluster in the database"""
        # Validate the status
        try:
            validated_status = validate_cluster_status(status)
        except ValueError as e:
            raise Exception(f"Invalid cluster status: {str(e)}")

        try:
            # Get user with org_id
            user = User.objects.select_related('org').get(id=user_id)

            # Generate short_name if not provided
            if short_name is None:
                short_name = generate_random_name(10)

            # Create cluster record using Django ORM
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
                instance_count=instance_count,
                image_id=image_id,
                short_name=short_name,
                created_at=timezone.now(),
                deleted_at=None
            )

            # Update cluster name based on org_id and id
            cluster.name = f'adviser-org-{user.org.id}-clst-{cluster.id}'
            cluster.save()

            # Convert to dict for easier serialization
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
                "instance_count": cluster.instance_count,
                "image_id": cluster.image_id,
                "short_name": cluster.short_name,
                "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None
            }

            return cluster_dict

        except User.DoesNotExist:
            raise Exception("User not found")
        except Exception as e:
            raise Exception(f"Error creating cluster: {str(e)}")

    def update_cluster_status(self, cluster_id, status):
        """Update cluster status in the database"""
        # Validate the status using canonical validation
        try:
            validated_status = validate_cluster_status(status)
        except ValueError as e:
            raise Exception(f"Invalid cluster status: {str(e)}")

        try:
            if validated_status == "DELETED":
                # Update with deleted_at timestamp
                updated_rows = Cluster.objects.filter(id=cluster_id).update(
                    status=validated_status,
                    deleted_at=timezone.now()
                )
            else:
                # Regular status update
                updated_rows = Cluster.objects.filter(id=cluster_id).update(
                    status=validated_status
                )

            # Check if the cluster exists
            if updated_rows == 0:
                raise Exception(f"Cluster not found with ID: {cluster_id}")

            return True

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
            "instance_count": cluster.instance_count,
            "image_id": cluster.image_id,
            "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
            "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None
        }

        return cluster_dict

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
                    "instance_count": cluster.instance_count,
                    "image_id": cluster.image_id,
                    "short_name": cluster.short_name,
                    "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                    "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None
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
                    "instance_count": cluster.instance_count,
                    "image_id": cluster.image_id,
                    "short_name": cluster.short_name,
                    "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                    "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None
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
                    "instance_count": cluster.instance_count,
                    "image_id": cluster.image_id,
                    "short_name": cluster.short_name,
                    "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                    "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None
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
        try:
            # Find a READY cluster for this user using Django ORM
            cluster = Cluster.objects.filter(
                user_id=user_id,
                status='READY'
            ).order_by('-created_at').first()

            if not cluster:
                return None

            # Update the cluster status to INUSE
            cluster.status = 'INUSE'
            cluster.save()

            # Convert to dict for easier serialization
            cluster_dict = {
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
                "instance_count": cluster.instance_count,
                "image_id": cluster.image_id,
                "short_name": cluster.short_name,
                "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None
            }

            return cluster_dict

        except Exception as e:
            raise Exception(f"Error allocating cluster: {str(e)}")

    def get_cluster_by_id_for_org(self, cluster_id, user_id):
        """Get cluster by ID if it belongs to the user's organization"""
        try:
            # Get user's org_id using Django ORM
            user = User.objects.select_related('org').get(id=user_id)
            org_id = user.org.id

            # Get cluster by ID and org_id using Django ORM
            cluster = Cluster.objects.get(id=cluster_id, org_id=org_id)

            # Convert to dict for easier serialization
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
                "instance_count": cluster.instance_count,
                "image_id": cluster.image_id,
                "short_name": cluster.short_name,
                "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None
            }

            return cluster_dict

        except User.DoesNotExist:
            raise Exception("User not found")
        except Cluster.DoesNotExist:
            raise Exception(f"Cluster not found with ID: {cluster_id}")
        except Exception as e:
            raise Exception(f"Error getting cluster: {str(e)}")

cluster_service = ClusterService()
