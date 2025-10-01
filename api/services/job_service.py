import os

from api.models import Job, User
from api.utils.logger import get_structured_logger
from api.utils.status_constants import validate_job_status
from django.utils import timezone


logger = get_structured_logger()

class JobService:
    def __init__(self):
        # Check if Azure functionality is enabled
        self.is_azure_enabled = os.environ.get("ENABLE_AZURE", "False") != "False"

    def create_job(self, user_id, run, work_dir, cluster_id, setup=None, mount=None, cloud="aws", container_image_uri=None):
        """Create a new job in the database"""

        # If Azure is disabled and cloud is Azure, change to AWS
        if not self.is_azure_enabled and cloud.lower() == "azure":
            cloud = "aws"

        try:
            # Get the user instance
            user = User.objects.get(id=user_id)

            # Create job using Django ORM
            job = Job.objects.create(
                user=user,
                status='PENDING',
                work_dir=work_dir,
                run=run,
                setup=setup,
                mount=mount,
                cloud=cloud,
                created_at=timezone.now(),
                cluster_id=cluster_id,
                container_image_uri=container_image_uri
            )

            # Reload with cluster data to get region
            job = Job.objects.select_related('cluster').get(id=job.id)

            # Convert to dict for easier serialization
            job_dict = {
                "id": job.id,
                "user_id": job.user.id,
                "status": job.status,
                "work_dir": job.work_dir,
                "run": job.run,
                "setup": job.setup,
                "mount": job.mount,
                "cloud": job.cloud,
                "created_at": job.created_at.isoformat() if job.created_at else None,
                "completed_at": job.completed_at.isoformat() if job.completed_at else None,
                "azure_storage_account": job.azure_storage_account,
                "azure_storage_resource_group": job.azure_storage_resource_group,
                "cluster_id": job.cluster_id,
                "bucket_name": job.bucket_name,
                "region": job.cluster.region if job.cluster else None,
                "cluster_name": job.cluster.name if job.cluster else None,
                "container_image_uri": job.container_image_uri
            }

            return job_dict

        except Exception as e:
            raise Exception(f"Error creating job: {str(e)}")

    def update_job_status(self, job_id, status):
        """Update job status in the database with transition validation"""
        # Validate and normalize the status using canonical validation
        try:
            db_status = validate_job_status(status)
        except ValueError as e:
            raise Exception(str(e))

        try:
            # Get the job
            job = Job.objects.get(id=job_id)
            current_status = job.status

            logger.debug("Updating job status", extra={"job_id": job_id, "current_status": current_status, "new_status": db_status, "operation": "status_update"})

            # Validate status transitions to prevent invalid state changes
            terminal_states = ['SUCCESS', 'FAIL', 'KILLED']
            if current_status in terminal_states and db_status not in terminal_states:
                logger.warning("Attempted invalid status transition from terminal state",
                             extra={"job_id": job_id,
                                   "current_status": current_status,
                                   "attempted_status": db_status,
                                   "operation": "status_transition_validation"})
                # Allow the transition but log it as suspicious
                logger.warning("Allowing suspicious status transition - this may indicate a race condition",
                             extra={"job_id": job_id,
                                   "current_status": current_status,
                                   "new_status": db_status,
                                   "operation": "status_transition_allowed"})

            # Update status using Django ORM
            job.status = db_status

            # Set completed_at timestamp if job is finishing (SUCCESS, FAIL, or KILLED)
            if db_status in ['SUCCESS', 'FAIL', 'KILLED'] and not job.completed_at:
                job.completed_at = timezone.now()
                logger.debug("Setting completed_at timestamp", extra={"job_id": job_id, "operation": "set_completion_timestamp", "status": db_status})

            job.save()

            logger.debug("Job status updated successfully", extra={"job_id": job_id, "new_status": db_status, "operation": "status_update_complete"})
            return True

        except Job.DoesNotExist:
            raise Exception(f"Job not found with ID: {job_id}")
        except Exception as e:
            raise Exception(f"Error updating job status: {str(e)}")

    def update_job_bucket_name(self, job_id, bucket_name):
        """Update job bucket name in the database"""
        try:
            # Get the job and update bucket name
            job = Job.objects.get(id=job_id)
            job.bucket_name = bucket_name
            job.save()
            return True

        except Job.DoesNotExist:
            raise Exception(f"Job not found with ID: {job_id}")
        except Exception as e:
            raise Exception(f"Error updating job bucket name: {str(e)}")

    def update_job_workdir(self, job_id, workdir):
        """Update job work directory in the database"""
        try:
            # Get the job and update work dir
            job = Job.objects.get(id=job_id)
            job.work_dir = work_dir
            job.save()
            return True

        except Job.DoesNotExist:
            raise Exception(f"Job not found with ID: {job_id}")
        except Exception as e:
            raise Exception(f"Error updating job work dir: {str(e)}")

    def update_job_azure_storage(self, job_id, storage_account, resource_group):
        """Update job Azure storage information in the database"""
        # If Azure is disabled, return success without updating
        if not self.is_azure_enabled:
            return True

        try:
            # Get the job and update Azure storage info
            job = Job.objects.get(id=job_id)
            job.azure_storage_account = storage_account
            job.azure_storage_resource_group = resource_group
            job.save()
            return True

        except Job.DoesNotExist:
            raise Exception(f"Job not found with ID: {job_id}")
        except Exception as e:
            raise Exception(f"Error updating job Azure storage: {str(e)}")

    def get_jobs_by_user(self, user_id, since=None):
        """Get all jobs for a specific user, optionally filtered by creation date"""
        try:
            # Start with base query
            queryset = Job.objects.select_related('cluster').filter(user_id=user_id)

            # Apply since filter if provided
            if since:
                from django.utils.dateparse import parse_datetime
                from django.utils import timezone

                # Parse the since timestamp
                since_datetime = parse_datetime(since)
                if not since_datetime:
                    raise Exception(f"Invalid timestamp format for 'since' parameter: {since}. Expected ISO 8601 format.")

                # Make sure it's timezone aware
                if since_datetime.tzinfo is None:
                    since_datetime = timezone.make_aware(since_datetime)

                # Apply the filter
                queryset = queryset.filter(created_at__gte=since_datetime)

            # Order by creation date
            jobs = queryset.order_by('-created_at')

            # Convert to list of dicts for easier serialization
            jobs_list = []
            for job in jobs:
                job_dict = {
                    "id": job.id,
                    "user_id": job.user.id,
                    "status": job.status,
                    "work_dir": job.work_dir,
                    "run": job.run,
                    "setup": job.setup,
                    "mount": job.mount,
                    "cloud": job.cloud,
                    "created_at": job.created_at.isoformat() if job.created_at else None,
                    "completed_at": job.completed_at.isoformat() if job.completed_at else None,
                    "azure_storage_account": job.azure_storage_account,
                    "azure_storage_resource_group": job.azure_storage_resource_group,
                    "cluster_id": job.cluster_id,
                    "bucket_name": job.bucket_name,
                    "region": job.cluster.region if job.cluster else None,
                    "cluster_name": job.cluster.name if job.cluster else None,
                    "container": job.container,
                    "image_id": job.image_id,
                    "registry_server": job.registry_server
                }
                jobs_list.append(job_dict)

            return jobs_list

        except Exception as e:
            raise Exception(f"Error retrieving jobs for user: {str(e)}")

    def get_job_by_id(self, job_id, user_id):
        """Get a specific job by ID for a user"""
        try:
            # Get job using Django ORM with cluster join to get region
            job = Job.objects.select_related('cluster').get(id=job_id, user_id=user_id)

            # Convert to dict for easier serialization
            job_dict = {
                "id": job.id,
                "user_id": job.user.id,
                "status": job.status,
                "work_dir": job.work_dir,
                "run": job.run,
                "setup": job.setup,
                "mount": job.mount,
                "cloud": job.cloud,
                "created_at": job.created_at.isoformat() if job.created_at else None,
                "completed_at": job.completed_at.isoformat() if job.completed_at else None,
                "azure_storage_account": job.azure_storage_account,
                "azure_storage_resource_group": job.azure_storage_resource_group,
                "cluster_id": job.cluster.id,
                "bucket_name": job.bucket_name,
                "region": job.cluster.region if job.cluster else None,
                "cluster_name": job.cluster.name if job.cluster else None,
                "container_image_uri": job.container_image_uri
            }

            return job_dict

        except Job.DoesNotExist:
            raise Exception(f"Job not found with ID: {job_id}")
        except Exception as e:
            raise Exception(f"Error retrieving job: {str(e)}")

    def kill_jobs_for_cluster(self, logger, cluster_id):
        """Kill all jobs associated with a cluster by setting their status to KILLED"""
        try:
            # Find all jobs that are not already completed (SUCCESS, FAIL, or KILLED) for this cluster
            jobs = Job.objects.filter(
                cluster_id=cluster_id
            ).exclude(
                status__in=['SUCCESS', 'FAIL', 'KILLED']
            )

            updated_count = 0
            for job in jobs:
                job.status = 'KILLED'
                job.completed_at = timezone.now()
                job.save()
                updated_count += 1
                logger.debug("Killed job due to cluster deletion", extra={
                    "job_id": job.id,
                    "cluster_id": cluster_id,
                    "operation": "cluster_deletion_job_kill"
                })

            logger.info("Jobs killed due to cluster deletion", extra={
                "cluster_id": cluster_id,
                "jobs_killed": updated_count,
                "operation": "cluster_deletion_job_kill_complete"
            })

            return updated_count

        except Exception as e:
            logger.error("Error killing jobs for cluster", extra={
                "cluster_id": cluster_id,
                "error": str(e),
                "operation": "cluster_deletion_job_kill_error"
            })
            raise Exception(f"Error killing jobs for cluster: {str(e)}")

job_service = JobService()
