import os
import logging
from django.utils import timezone
from ..models import Job, User

logger = logging.getLogger(__name__)

class JobService:
    def __init__(self):
        # Check if Azure functionality is enabled
        self.is_azure_enabled = os.environ.get("ENABLE_AZURE", "False") != "False"
    
    def create_job(self, user_id, run, work_dir, cluster_id, setup=None, mount=None, cloud="aws"):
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
                cluster_id=cluster_id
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
                "cluster_name": job.cluster.name if job.cluster else None
            }
            
            return job_dict
            
        except Exception as e:
            raise Exception(f"Error creating job: {str(e)}")
    
    def update_job_status(self, job_id, status):
        """Update job status in the database"""
        # Map various input status names to database values
        status_mapping = {
            # Success mappings
            'SUCCESS': 'SUCCESS',
            'COMPLETED': 'SUCCESS', 
            'DONE': 'SUCCESS',
            'SUCCEEDED': 'SUCCESS',
            # Failure mappings
            'FAIL': 'FAIL',
            'FAILED': 'FAIL',
            'ERROR': 'FAIL',
            'FAILURE': 'FAIL',
            # Direct mappings
            'PENDING': 'PENDING', 
            'RUNNING': 'RUNNING'
        }
        
        # Convert to database value
        db_status = status_mapping.get(status.upper(), status.upper())
        
        # Validate against database values
        valid_db_statuses = ['PENDING', 'RUNNING', 'SUCCESS', 'FAIL']
        if db_status not in valid_db_statuses:
            raise Exception(f"Invalid status '{status}' (maps to '{db_status}'). Must map to one of: {', '.join(valid_db_statuses)}")
        
        try:
            # Get the job
            job = Job.objects.get(id=job_id)
            current_status = job.status
            
            logger.debug(f"Updating job {job_id} from status '{current_status}' to '{db_status}'")
            
            # Update status using Django ORM
            job.status = db_status
            
            # Set completed_at timestamp if job is finishing (SUCCESS or FAIL)
            if db_status in ['SUCCESS', 'FAIL']:
                job.completed_at = timezone.now()
                logger.debug(f"Setting completed_at timestamp for job {job_id}")
            
            job.save()
            
            logger.debug(f"Job {job_id} status updated successfully to '{db_status}'")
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
                    "cluster_name": job.cluster.name if job.cluster else None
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
                "cluster_name": job.cluster.name if job.cluster else None
            }
            
            return job_dict
            
        except Job.DoesNotExist:
            raise Exception(f"Job not found with ID: {job_id}")
        except Exception as e:
            raise Exception(f"Error retrieving job: {str(e)}")

job_service = JobService()