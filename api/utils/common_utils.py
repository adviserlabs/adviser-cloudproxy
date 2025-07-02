# middleware/common_utils.py

from datetime import datetime

def calculate_cluster_minutes(cluster):
    created_time = cluster.created_at.timestamp()
    deleted_time = cluster.deleted_at.timestamp() if cluster.deleted_at else datetime.utcnow().timestamp()
    return int((deleted_time - created_time) / 60)

def calculate_total_cluster_minutes(clusters):
    return sum(calculate_cluster_minutes(cluster) for cluster in clusters)

def strip_organization_prefix(org_name):
    """Strip environment prefixes from organization names before returning to clients."""
    if not org_name:
        return org_name
    
    prefixes = ["dev-", "stg-", "prd-", "unk-"]
    for prefix in prefixes:
        if org_name.startswith(prefix):
            return org_name[len(prefix):]
    return org_name
