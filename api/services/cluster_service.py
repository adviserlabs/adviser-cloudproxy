import os
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import datetime
from .database import get_db

class ClusterService:
    def __init__(self):
        pass

    def create_cluster(self, user_id, cloud, instance_type, region, setup, work_dir, status="PENDING", instance_count=1, image_id=None):
        """Create a new cluster in the database"""
        db = next(get_db())
        try:
            # Get user org_id
            user_query = text("SELECT org_id FROM user WHERE id = :user_id")
            user_result = db.execute(user_query, {"user_id": user_id}).fetchone()

            if not user_result:
                raise Exception("User not found")

            org_id = user_result[0]

            # Insert cluster record
            insert_query = text("""
                INSERT INTO cluster (
                    name, cloud, org_id, status, work_dir, setup, user_id,
                    instance_type, region, instance_count, image_id, created_at, deleted_at
                ) VALUES (
                    '', :cloud, :org_id, :status, :work_dir, :setup, :user_id,
                    :instance_type, :region, :instance_count, :image_id, NOW(), NULL
                )
            """)
            result = db.execute(insert_query, {
                "cloud": cloud,
                "org_id": org_id,
                "status": status,
                "work_dir": work_dir,
                "setup": setup,
                "user_id": user_id,
                "instance_type": instance_type,
                "region": region,
                "instance_count": instance_count,
                "image_id": image_id
            })
            cluster_id = result.lastrowid

            # Update cluster name based on org_id and id
            update_query = text("""
                UPDATE cluster
                SET name = CONCAT('adviser-org-', :org_id, '-clst-', :cluster_id)
                WHERE id = :cluster_id
            """)
            db.execute(update_query, {"cluster_id": cluster_id, "org_id": org_id})

            # Fetch the created cluster
            get_query = text("SELECT * FROM cluster WHERE id = :cluster_id")
            cluster = db.execute(get_query, {"cluster_id": cluster_id}).fetchone()

            db.commit()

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

        except Exception as e:
            db.rollback()
            raise Exception(f"Error creating cluster: {str(e)}")
        finally:
            db.close()

    def update_cluster_status(self, cluster_id, status):
        """Update cluster status in the database"""
        db = next(get_db())
        try:
            if status == "DELETED":
                # Update with deleted_at timestamp
                update_query = text("""
                    UPDATE cluster
                    SET status = :status, deleted_at = NOW()
                    WHERE id = :cluster_id
                """)
            else:
                # Regular status update
                update_query = text("""
                    UPDATE cluster
                    SET status = :status
                    WHERE id = :cluster_id
                """)

            result = db.execute(update_query, {
                "status": status,
                "cluster_id": cluster_id
            })

            # Check if the cluster exists
            if result.rowcount == 0:
                raise Exception(f"Cluster not found with ID: {cluster_id}")

            db.commit()
            return True

        except Exception as e:
            db.rollback()
            raise Exception(f"Error updating cluster status: {str(e)}")
        finally:
            db.close()

    def get_cluster_by_id(self, cluster_id, user_id=None):
        """Get cluster by ID, optionally filtering by user_id"""
        db = next(get_db())
        try:
            if user_id:
                # Get cluster by ID for a specific user
                query = text("""
                    SELECT * FROM cluster
                    WHERE id = :cluster_id AND user_id = :user_id
                """)
                cluster = db.execute(query, {
                    "cluster_id": cluster_id,
                    "user_id": user_id
                }).fetchone()
            else:
                # Get cluster by ID without user filtering
                query = text("SELECT * FROM cluster WHERE id = :cluster_id")
                cluster = db.execute(query, {"cluster_id": cluster_id}).fetchone()

            if not cluster:
                raise Exception(f"Cluster not found with ID: {cluster_id}")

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

        except Exception as e:
            raise Exception(f"Error getting cluster: {str(e)}")
        finally:
            db.close()

    def get_clusters_for_user(self, user_id, include_deleted=False):
        """Get all clusters for a specific user"""
        db = next(get_db())
        try:
            query = text("""
                SELECT * FROM cluster
                WHERE user_id = :user_id
                ORDER BY created_at DESC
            """)

            clusters = db.execute(query, {"user_id": user_id}).fetchall()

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
                    "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                    "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None
                }
                cluster_list.append(cluster_dict)

            return cluster_list

        except Exception as e:
            raise Exception(f"Error getting clusters for user: {str(e)}")
        finally:
            db.close()

    def get_clusters_for_org(self, user_id, include_deleted=False):
        """Get all clusters for a user's organization"""
        db = next(get_db())
        try:
            # First get the user's org_id
            user_query = text("SELECT org_id FROM user WHERE id = :user_id")
            user_result = db.execute(user_query, {"user_id": user_id}).fetchone()

            if not user_result:
                raise Exception("User not found")

            org_id = user_result[0]

            # Build the query based on whether to include deleted clusters
            if include_deleted:
                query = text("""
                    SELECT * FROM cluster
                    WHERE org_id = :org_id
                    ORDER BY created_at DESC
                """)
            else:
                query = text("""
                    SELECT * FROM cluster
                    WHERE org_id = :org_id AND (deleted_at IS NULL OR status != 'DELETED')
                    ORDER BY created_at DESC
                """)

            clusters = db.execute(query, {"org_id": org_id}).fetchall()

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
                    "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                    "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None
                }
                cluster_list.append(cluster_dict)

            return cluster_list

        except Exception as e:
            raise Exception(f"Error getting clusters for organization: {str(e)}")
        finally:
            db.close()

    def get_clusters_for_org_user(self, admin_user_id, target_user_id, include_deleted=False):
        """Get all clusters for a specific user within the admin's organization"""
        db = next(get_db())
        try:
            # First verify the admin's org_id
            admin_query = text("SELECT org_id FROM user WHERE id = :user_id")
            admin_result = db.execute(admin_query, {"user_id": admin_user_id}).fetchone()

            if not admin_result:
                raise Exception("Admin user not found")

            org_id = admin_result[0]

            # Then verify the target user belongs to the same org
            target_query = text("SELECT org_id FROM user WHERE id = :user_id")
            target_result = db.execute(target_query, {"user_id": target_user_id}).fetchone()

            if not target_result:
                raise Exception("Target user not found")

            if target_result[0] != org_id:
                raise Exception("Target user is not in the same organization")

            # Build the query based on whether to include deleted clusters
            if include_deleted:
                query = text("""
                    SELECT * FROM cluster
                    WHERE user_id = :user_id AND org_id = :org_id
                    ORDER BY created_at DESC
                """)
            else:
                query = text("""
                    SELECT * FROM cluster
                    WHERE user_id = :user_id AND org_id = :org_id
                    AND (deleted_at IS NULL OR status != 'DELETED')
                    ORDER BY created_at DESC
                """)

            clusters = db.execute(query, {
                "user_id": target_user_id,
                "org_id": org_id
            }).fetchall()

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
                    "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                    "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None
                }
                cluster_list.append(cluster_dict)

            return cluster_list

        except Exception as e:
            raise Exception(f"Error getting clusters for user in organization: {str(e)}")
        finally:
            db.close()

    def allocate_cluster(self, user_id):
        """Find a READY cluster for the user and change its status to INUSE"""
        db = next(get_db())
        try:
            # Find a READY cluster for this user
            query = text("""
                SELECT * FROM cluster
                WHERE user_id = :user_id AND status = 'READY'
                ORDER BY created_at DESC LIMIT 1
            """)

            cluster = db.execute(query, {"user_id": user_id}).fetchone()

            if not cluster:
                return None

            # Update the cluster status to INUSE
            update_query = text("""
                UPDATE cluster
                SET status = 'INUSE'
                WHERE id = :cluster_id
            """)

            db.execute(update_query, {"cluster_id": cluster.id})
            db.commit()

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
                "created_at": cluster.created_at.isoformat() if cluster.created_at else None,
                "deleted_at": cluster.deleted_at.isoformat() if cluster.deleted_at else None
            }

            return cluster_dict

        except Exception as e:
            db.rollback()
            raise Exception(f"Error allocating cluster: {str(e)}")
        finally:
            db.close()

    def get_cluster_by_id_for_org(self, cluster_id, user_id):
        """Get cluster by ID if it belongs to the user's organization"""
        db = next(get_db())
        try:
            # Get user's org_id
            user_query = text("SELECT org_id FROM user WHERE id = :user_id")
            user_result = db.execute(user_query, {"user_id": user_id}).fetchone()
            
            if not user_result:
                raise Exception("User not found")
            
            org_id = user_result[0]
            
            # Get cluster by ID and org_id
            query = text("""
                SELECT * FROM cluster
                WHERE id = :cluster_id AND org_id = :org_id
            """)
            cluster = db.execute(query, {
                "cluster_id": cluster_id,
                "org_id": org_id
            }).fetchone()
            
            if not cluster:
                raise Exception(f"Cluster not found with ID: {cluster_id}")
            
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
            
        except Exception as e:
            raise Exception(f"Error getting cluster: {str(e)}")
        finally:
            db.close()

cluster_service = ClusterService()
