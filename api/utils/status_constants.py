"""
Canonical status constants and validation utilities.

This module provides centralized definitions for all valid status values
and validation functions to ensure consistency across the application.
"""

# Valid Job Status Values (all caps)
class JobStatus:
    PENDING = 'PENDING'
    TRANSFER = 'TRANSFER'
    DEPLOYED = 'DEPLOYED'
    STARTED = 'STARTED'
    RUNNING = 'RUNNING'
    IDLE = 'IDLE'
    SUCCESS = 'SUCCESS'
    FAIL = 'FAIL'
    KILLED = 'KILLED'

    # List of all valid statuses
    ALL = [PENDING, TRANSFER, DEPLOYED, STARTED, RUNNING, IDLE, SUCCESS, FAIL, KILLED]

# Valid Cluster Status Values (all caps)
class ClusterStatus:
    PENDING = 'PENDING'
    INUSE = 'INUSE'
    READY = 'READY'
    DELETED = 'DELETED'

    # List of all valid statuses
    ALL = [PENDING, INUSE, READY, DELETED]

def validate_job_status(status):
    """
    Validate and normalize a job status value.

    Args:
        status (str): The status to validate

    Returns:
        str: The normalized status value

    Raises:
        ValueError: If the status is invalid
    """
    if not status:
        raise ValueError("Status cannot be empty")

    status_upper = status.upper()

    # Map common aliases to canonical values
    status_mapping = {
        # Success mappings
        'SUCCESS': JobStatus.SUCCESS,
        'COMPLETED': JobStatus.SUCCESS,
        'DONE': JobStatus.SUCCESS,
        'SUCCEEDED': JobStatus.SUCCESS,
        # Failure mappings
        'FAIL': JobStatus.FAIL,
        'FAILED': JobStatus.FAIL,
        'ERROR': JobStatus.FAIL,
        'FAILURE': JobStatus.FAIL,
        # Killed mappings
        'KILLED': JobStatus.KILLED,
        # Direct mappings
        'PENDING': JobStatus.PENDING,
        'TRANSFER': JobStatus.TRANSFER,
        'DEPLOYED': JobStatus.DEPLOYED,
        'STARTED': JobStatus.STARTED,
        'RUNNING': JobStatus.RUNNING,
        'IDLE': JobStatus.IDLE,
    }

    normalized_status = status_mapping.get(status_upper, status_upper)

    if normalized_status not in JobStatus.ALL:
        raise ValueError(f"Invalid job status '{status}'. Valid values are: {', '.join(JobStatus.ALL)}")

    return normalized_status

def validate_cluster_status(status):
    """
    Validate and normalize a cluster status value.

    Args:
        status (str): The status to validate

    Returns:
        str: The normalized status value

    Raises:
        ValueError: If the status is invalid
    """
    if not status:
        raise ValueError("Status cannot be empty")

    status_upper = status.upper()

    if status_upper not in ClusterStatus.ALL:
        raise ValueError(f"Invalid cluster status '{status}'. Valid values are: {', '.join(ClusterStatus.ALL)}")

    return status_upper