import os
from sqlalchemy.orm import Session
from sqlalchemy import text
from .database import get_db

class JobService:
    def __init__(self):
        # Check if Azure functionality is enabled
        self.is_azure_enabled = os.environ.get("ENABLE_AZURE", "False") != "False"
    
    def create_job(self, user_id, run, work_dir, cluster_id, setup=None, mount=None, cloud="aws"):
        """Create a new job in the database"""
        
        # If Azure is disabled and cloud is Azure, change to AWS
        if not self.is_azure_enabled and cloud.lower() == "azure":
            cloud = "aws"
        
        db = next(get_db())
        try:            
            # Insert job record
            insert_query = text("""
                INSERT INTO job (
                    user_id, status, work_dir, run, setup, mount, cloud, 
                    created_at, azure_storage_account, azure_storage_resource_group, 
                    cluster_id, bucket_name
                ) VALUES (
                    :user_id, 'RUNNING', :work_dir, :run, :setup, :mount, :cloud,
                    NOW(), NULL, NULL, :cluster_id, NULL
                )
            """)
            
            result = db.execute(insert_query, {
                "user_id": user_id,
                "work_dir": work_dir,
                "run": run,
                "setup": setup,
                "mount": mount,
                "cloud": cloud,
                "cluster_id": cluster_id
            })
            
            job_id = result.lastrowid
            
            # Fetch the created job
            get_query = text("SELECT * FROM job WHERE id = :job_id")
            job = db.execute(get_query, {"job_id": job_id}).fetchone()
            
            db.commit()
            
            # Convert to dict for easier serialization
            job_dict = {
                "id": job.id,
                "user_id": job.user_id,
                "status": job.status,
                "work_dir": job.work_dir,
                "run": job.run,
                "setup": job.setup,
                "mount": job.mount,
                "cloud": job.cloud,
                "created_at": job.created_at.isoformat() if job.created_at else None,
                "azure_storage_account": job.azure_storage_account,
                "azure_storage_resource_group": job.azure_storage_resource_group,
                "cluster_id": job.cluster_id,
                "bucket_name": job.bucket_name
            }
            
            return job_dict
            
        except Exception as e:
            db.rollback()
            raise Exception(f"Error creating job: {str(e)}")
        finally:
            db.close()
    
    def update_job_status(self, job_id, status):
        """Update job status in the database"""
        db = next(get_db())
        try:
            update_query = text("""
                UPDATE job 
                SET status = :status 
                WHERE id = :job_id
            """)
                
            result = db.execute(update_query, {
                "status": status,
                "job_id": job_id
            })
            
            # Check if the job exists
            if result.rowcount == 0:
                raise Exception(f"Job not found with ID: {job_id}")
            
            db.commit()
            return True
            
        except Exception as e:
            db.rollback()
            raise Exception(f"Error updating job status: {str(e)}")
        finally:
            db.close()
    
    def update_job_bucket_name(self, job_id, bucket_name):
        """Update job bucket name in the database"""
        db = next(get_db())
        try:
            update_query = text("""
                UPDATE job 
                SET bucket_name = :bucket_name 
                WHERE id = :job_id
            """)
                
            result = db.execute(update_query, {
                "bucket_name": bucket_name,
                "job_id": job_id
            })
            
            # Check if the job exists
            if result.rowcount == 0:
                raise Exception(f"Job not found with ID: {job_id}")
            
            db.commit()
            return True
            
        except Exception as e:
            db.rollback()
            raise Exception(f"Error updating job bucket name: {str(e)}")
        finally:
            db.close()
    
    def update_job_azure_storage(self, job_id, storage_account, resource_group):
        """Update job Azure storage information in the database"""
        # If Azure is disabled, return success without updating
        if not self.is_azure_enabled:
            return True
            
        db = next(get_db())
        try:
            update_query = text("""
                UPDATE job 
                SET azure_storage_account = :storage_account,
                    azure_storage_resource_group = :resource_group
                WHERE id = :job_id
            """)
                
            result = db.execute(update_query, {
                "storage_account": storage_account,
                "resource_group": resource_group,
                "job_id": job_id
            })
            
            # Check if the job exists
            if result.rowcount == 0:
                raise Exception(f"Job not found with ID: {job_id}")
            
            db.commit()
            return True
            
        except Exception as e:
            db.rollback()
            raise Exception(f"Error updating job Azure storage: {str(e)}")
        finally:
            db.close()

job_service = JobService()