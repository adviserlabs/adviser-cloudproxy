# middleware/common_utils.py

from datetime import datetime

def calculate_cluster_minutes(cluster):
    created_time = cluster.created_at.timestamp()
    deleted_time = cluster.deleted_at.timestamp() if cluster.deleted_at else datetime.utcnow().timestamp()
    return int((deleted_time - created_time) / 60)

def calculate_total_cluster_minutes(clusters):
    return sum(calculate_cluster_minutes(cluster) for cluster in clusters)
