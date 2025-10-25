import os
import re
import sys
from loguru import logger
from typing import Dict, Any, Optional


class SensitiveDataFilter:
    """Filter for detecting and redacting sensitive data from log messages."""

    @staticmethod
    def _should_skip_filtering() -> bool:
        """Check if sensitive data filtering should be skipped based on environment."""
        try:
            from django.conf import settings
            return getattr(settings, "ADVISER_ENV", "") != "prod"
        except ImportError:
            # If Django is not available, check environment variable directly
            return os.getenv("ADVISER_ENV") != "prod"

    SENSITIVE_PATTERNS = [
        # API Keys and Tokens
        (r'(?i)(api[_-]?key|token|secret|password|pass|pwd)["\'\s]*[=:]["\'\s]*([a-zA-Z0-9_\-+/=]{8,})', r'\1=***REDACTED***'),

        # AWS Access Keys
        (r'(AKIA[0-9A-Z]{16})', r'***REDACTED_AWS_ACCESS_KEY***'),
        (r'([0-9a-zA-Z/+]{40})', r'***REDACTED_AWS_SECRET_KEY***'),

        # Generic secret patterns - Bearer tokens
        (r'(?i)(bearer\s+)([a-zA-Z0-9_\-+/=\.]{20,})', r'\1***REDACTED***'),
        (r'(?i)(authorization:\s*bearer\s+)([a-zA-Z0-9_\-+/=\s\.]{20,})', r'\1***REDACTED***'),

        # Credit Card Numbers (basic patterns)
        (r'(\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4})', r'***REDACTED_CC***'),

        # SSH Keys
        (r'(-----BEGIN [A-Z\s]+PRIVATE KEY-----[\s\S]*?-----END [A-Z\s]+PRIVATE KEY-----)', r'***REDACTED_SSH_KEY***'),

        # Database connection strings
        (r'(?i)(postgres|mysql|mongodb)://[^:\s]+:[^@\s]+@', r'\1://***REDACTED***:***REDACTED***@'),

        # JWT Tokens (comprehensive patterns)
        (r'(eyJ[a-zA-Z0-9_\-+/=]+\.[a-zA-Z0-9_\-+/=]+\.[a-zA-Z0-9_\-+/=]+)', r'***REDACTED_JWT***'),
        (r'(eyJ[a-zA-Z0-9_\-+/=]+)', r'***REDACTED_JWT***'),

        # Access tokens in various formats
        (r'(?i)(access_token|accesstoken)["\'\s]*[=:]["\'\s]*([a-zA-Z0-9_\-+/=\.]{20,})', r'\1=***REDACTED_ACCESS_TOKEN***'),
        (r'(?i)(refresh_token|refreshtoken)["\'\s]*[=:]["\'\s]*([a-zA-Z0-9_\-+/=\.]{20,})', r'\1=***REDACTED_REFRESH_TOKEN***'),

        # Auth0 responses containing tokens (covers various dict formats)
        (r'(?i)(auth0_response=\{[^}]*(?:access_token|refresh_token)[^}]*\})', r'***REDACTED_AUTH0_RESPONSE***'),

        # Dictionary-style patterns for tokens
        (r"('access_token':\s*'[^']*')", r"'access_token': '***REDACTED_ACCESS_TOKEN***'"),
        (r"('refresh_token':\s*'[^']*')", r"'refresh_token': '***REDACTED_REFRESH_TOKEN***'"),
        (r'("access_token":\s*"[^"]*")', r'"access_token": "***REDACTED_ACCESS_TOKEN***"'),
        (r'("refresh_token":\s*"[^"]*")', r'"refresh_token": "***REDACTED_REFRESH_TOKEN***"'),

        # Email addresses in sensitive contexts
        (r'(?i)(user[_-]?email|email)["\'\s]*[=:]["\'\s]*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})', r'\1=***REDACTED_EMAIL***'),
        (r'(?i)(email):\s*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})', r'\1: ***REDACTED_EMAIL***'),
    ]

    @classmethod
    def filter_sensitive_data(cls, message: str) -> str:
        """Apply sensitive data filtering to a log message."""
        # Skip filtering if in stage or dev environment
        if cls._should_skip_filtering():
            return message

        filtered_message = message
        for pattern, replacement in cls.SENSITIVE_PATTERNS:
            filtered_message = re.sub(pattern, replacement, filtered_message)
        return filtered_message


def get_request_id() -> Optional[str]:
    """Get the current request ID if available."""
    try:
        from ..middleware import get_current_request_id
        return get_current_request_id()
    except ImportError:
        return None


def format_log_record(record: Dict[str, Any]) -> str:
    """Custom formatter for log records with request ID and structured data."""
    # Get request ID
    request_id = get_request_id()

    # Base format - build the string directly instead of using .format()
    level_str = record["level"].name
    time_str = record["time"].strftime("%m-%d %H:%M:%S")
    file_str = record["file"].name
    line_str = record["line"]
    message_str = str(record["message"])
    request_suffix = f" | request_id={request_id}" if request_id else ""

    formatted = f"{level_str} {time_str} {file_str}:{line_str}] {message_str}{request_suffix}"

    extra_data = {k: v for k, v in record["extra"].items() if not k.startswith("_")}
    if extra_data:
        # Safely format extra data, escaping any problematic characters
        extra_parts = []
        for k, v in extra_data.items():
            # Convert value to string and escape any curly braces
            v_str = str(v).replace("{", "{{").replace("}", "}}")
            extra_parts.append(f"{k}={v_str}")
        formatted += " | " + " | ".join(extra_parts)

    return formatted + "\n"


class LoguruLoggerSingleton:
    """Singleton wrapper for Loguru logger with sensitive data filtering."""

    _instance = None

    @staticmethod
    def get_logger():
        if LoguruLoggerSingleton._instance is None:
            LoguruLoggerSingleton()
        return LoguruLoggerSingleton._instance

    def __init__(self):
        if LoguruLoggerSingleton._instance is not None:
            raise Exception("This class is a singleton!")
        else:
            LoguruLoggerSingleton._instance = self._init_logger()

    def _init_logger(self):
        """Initialize Loguru logger with custom configuration."""
        # Remove default handler
        logger.remove()

        # Determine log level
        log_level = os.getenv('LOG_LEVEL', 'INFO').upper()

        # Add console handler with filtering
        logger.add(
            sys.stdout,
            format=format_log_record,
            level=log_level,
            filter=self._filter_sensitive_data,
            colorize=True,
            backtrace=True,
            diagnose=True
        )

        # Add file handler if LOG_FILE is set
        log_file = os.getenv('LOG_FILE')
        if log_file:
            logger.add(
                log_file,
                format=format_log_record,
                level=log_level,
                filter=self._filter_sensitive_data,
                rotation="10 MB",
                retention="7 days",
                compression="gz"
            )

        return logger

    def _filter_sensitive_data(self, record: Dict[str, Any]) -> bool:
        """Filter sensitive data from log records."""
        # Skip filtering if in stage or dev environment
        if SensitiveDataFilter._should_skip_filtering():
            return True

        # Apply sensitive data filtering to the message
        if isinstance(record["message"], str):
            record["message"] = SensitiveDataFilter.filter_sensitive_data(record["message"])

        # Filter extra fields that might contain sensitive data
        for key, value in record.get("extra", {}).items():
            if isinstance(value, str):
                record["extra"][key] = SensitiveDataFilter.filter_sensitive_data(value)
            elif isinstance(value, dict):
                # Handle dictionary values that might contain sensitive data
                record["extra"][key] = self._filter_dict_sensitive_data(value)

        return True

    def _filter_dict_sensitive_data(self, data: dict) -> dict:
        """Filter sensitive data from dictionary values."""
        # Skip filtering if in stage or dev environment
        if SensitiveDataFilter._should_skip_filtering():
            return data

        filtered_data = {}
        for key, value in data.items():
            if isinstance(value, str):
                # Check for sensitive keys
                if key.lower() in ['access_token', 'refresh_token', 'token', 'secret', 'password', 'api_key']:
                    filtered_data[key] = '***REDACTED***'
                else:
                    filtered_data[key] = SensitiveDataFilter.filter_sensitive_data(value)
            elif isinstance(value, dict):
                filtered_data[key] = self._filter_dict_sensitive_data(value)
            else:
                filtered_data[key] = value
        return filtered_data


# Create logger instance
_logger_instance = LoguruLoggerSingleton.get_logger()


def get_structured_logger():
    """Get the structured logger instance with helper methods."""
    return StructuredLogger()


class StructuredLogger:
    """Wrapper class providing structured logging methods."""

    def __init__(self):
        # Use depth=1 to skip the lines below when logging the stack trace
        self.logger = _logger_instance.opt(depth=1)
        self.c: dict[str, Any] = {}

    def debug(self, message: str, **kwargs):
        """Log debug message with structured data."""
        self.logger.debug(message, **{**self.c, **kwargs})

    def info(self, message: str, **kwargs):
        """Log info message with structured data."""
        self.logger.info(message, **{**self.c, **kwargs})

    def warning(self, message: str, **kwargs):
        """Log warning message with structured data."""
        self.logger.warning(message, **{**self.c, **kwargs})

    def error(self, message: str, **kwargs):
        """Log error message with structured data."""
        self.logger.error(message, **{**self.c, **kwargs})

    def context(self, **kwargs):
        self.c.update(kwargs)

# Backward compatibility - expose the logger as before
class LoggerSingleton:
    """Backward compatibility wrapper for existing code."""

    @staticmethod
    def get_logger():
        return _logger_instance


def apply_regex_filters(line: str, filter_rules: list) -> str:
    """
    Apply regex replacements to a line based on provided filter rules.

    Args:
        line: A line of text to filter
        filter_rules: List of (regex_pattern, replacement) tuples

    Returns:
        The line with regex patterns replaced according to the rules
    """
    filtered_line = line
    for pattern, replacement in filter_rules:
        filtered_line = re.sub(pattern, replacement, filtered_line)

    return filtered_line


# Subprocess output filter rules
SUBPROCESS_FILTER_RULES = [
    (r".*?networkx backend defined more than once: nx-loopback.*$", ""),
    (r".*?backends\.update\(_get_backends\(\"networkx\.backends\"\)\).*$", ""),
    (r"^.*?Job finished \(status: .+?\)\..*$", ""),
    (r"private_skypilot\.sky\.execution:", ""),
    (r"-> \~/sky_", "~/adviser_"),
    (r"sky\.exceptions\.", "adviser.exceptions."),
    (r"View logs: sky api logs.*$", ""),
    (r"SkyPilot", "Adviser"),
    (r"skypilot", "Adviser"),
    (r"Skypilot", "Adviser"),
    (r"^DEBUG WORKER: .*$", "")
]


def filter_subprocess_output_regex(line: str) -> str:
    """
    Apply regex replacements to subprocess output lines.

    Args:
        line: A line of subprocess output

    Returns:
        The line with regex patterns replaced according to subprocess filter rules,
        or the original line if filtering is disabled
    """
    # Import here to avoid circular imports
    from django.conf import settings

    # If filtering is disabled, return the line unchanged
    if not settings.ADVISER_STREAM_FILTER:
        return line

    return apply_regex_filters(line, SUBPROCESS_FILTER_RULES)


def inspect_adviser_runner_messages(line: str, job_id: Optional[str] = None) -> bool:
    """
    Inspect output lines for AdviserRunner:: messages and take appropriate actions.

    This function looks for specific AdviserRunner messages in the stream and performs
    actions like updating job status in the database.

    Args:
        line: A line of subprocess output to inspect
        job_id: The current job ID to update (optional, required for status updates)

    Returns:
        bool: True if an AdviserRunner message was found and processed, False otherwise

    Example messages:
        - "AdviserRunner::UserJobStatus=SUCCESS"
        - "AdviserRunner::UserJobStatus=FAILURE (9)"
        - "AdviserRunner::UserJobProgress=50"
    """
    if not line or 'AdviserRunner::' not in line:
        return False

    logger = get_structured_logger()

    # Pattern for job status messages: AdviserRunner::UserJobStatus=STATUS [optional (exit_code)]
    exit_status_pattern = r'AdviserRunner::UserJobStatus=(\w+)(?:\s+\((\d+)\))?'
    exit_match = re.search(exit_status_pattern, line)

    if exit_match:
        status = exit_match.group(1)  # SUCCESS, FAILURE, etc.
        exit_code = exit_match.group(2)  # Optional exit code

        logger.info("AdviserRunner job status detected",
                   status=status,
                   exit_code=exit_code,
                   job_id=job_id,
                   operation="stream_inspection")

        if job_id:
            try:
                # Import here to avoid circular imports
                from ..services.job_service import JobService
                from ..services.cluster_service import ClusterService
                from ..utils.status_constants import validate_job_status, ClusterStatus

                job_service = JobService()
                cluster_service = ClusterService()

                # Map AdviserRunner status to job status
                status_mapping = {
                    'SUCCESS': 'SUCCESS',
                    'FAILURE': 'FAIL',
                }

                db_status = status_mapping.get(status, status)

                # Validate and update job status
                try:
                    validated_status = validate_job_status(db_status)
                    job_service.update_job_status(job_id, validated_status)

                    logger.info("Job status updated from AdviserRunner message",
                               job_id=job_id,
                               old_status="RUNNING",  # Assume it was running
                               new_status=validated_status,
                               exit_code=exit_code,
                               operation="stream_inspection_status_update")

                except Exception as status_error:
                    logger.error("Failed to update job status from AdviserRunner message",
                                job_id=job_id,
                                status=db_status,
                                error=str(status_error),
                                operation="stream_inspection_status_update")

                # Update cluster status based on job status
                try:
                    # Get the job to find its cluster_id
                    from ..models import Job
                    job = Job.objects.select_related('cluster').get(id=job_id)

                    if job.cluster_id:
                        cluster_id = job.cluster_id

                        # Check current cluster status - don't update if DELETED
                        if job.cluster and job.cluster.status == ClusterStatus.DELETED:
                            logger.debug("Cluster already DELETED, skipping status update",
                                        cluster_id=cluster_id,
                                        job_id=job_id,
                                        job_status=status,
                                        operation="stream_inspection_cluster_update")
                        else:
                            # Determine cluster status based on job status
                            if status == 'RUNNING':
                                # Job is running, cluster should be INUSE
                                cluster_status = ClusterStatus.INUSE
                                logger.info("Setting cluster to INUSE based on running job",
                                           cluster_id=cluster_id,
                                           job_id=job_id,
                                           job_status=status,
                                           operation="stream_inspection_cluster_update")
                            else:
                                # Job completed (SUCCESS, FAILURE, or any other status)
                                # Cluster should be returned to READY for reuse
                                cluster_status = ClusterStatus.READY
                                logger.info("Setting cluster to READY based on completed job",
                                           cluster_id=cluster_id,
                                           job_id=job_id,
                                           job_status=status,
                                           operation="stream_inspection_cluster_update")

                            # Update cluster status
                            cluster_service.update_cluster_status(logger, cluster_id, cluster_status)

                            logger.info("Cluster status updated from AdviserRunner message",
                                       cluster_id=cluster_id,
                                       job_id=job_id,
                                       cluster_status=cluster_status,
                                       job_status=status,
                                       operation="stream_inspection_cluster_update")
                    else:
                        logger.debug("Job has no associated cluster, skipping cluster status update",
                                    job_id=job_id,
                                    operation="stream_inspection_cluster_update")

                except Exception as cluster_error:
                    logger.error("Failed to update cluster status from AdviserRunner message",
                                job_id=job_id,
                                status=status,
                                error=str(cluster_error),
                                operation="stream_inspection_cluster_update")

            except Exception as e:
                logger.error("Error processing AdviserRunner job status",
                            job_id=job_id,
                            status=status,
                            error=str(e),
                            operation="stream_inspection")
        else:
            logger.warning("AdviserRunner job status detected but no job_id provided",
                          status=status,
                          operation="stream_inspection")

        return True

    # Pattern for progress messages: AdviserRunner::UserJobProgress=NUMBER
    progress_pattern = r'AdviserRunner::UserJobProgress=(\d+)'
    progress_match = re.search(progress_pattern, line)

    if progress_match:
        progress = progress_match.group(1)

        logger.info("AdviserRunner progress detected",
                   progress=progress,
                   job_id=job_id,
                   operation="stream_inspection")

        # TODO: In the future, we might want to:
        # 1. Update job progress in database
        # 2. Send progress updates to clients via WebSocket
        # 3. Update job status to RUNNING if it was IDLE

        return True

    # Pattern for other AdviserRunner messages
    general_pattern = r'AdviserRunner::(.*)'
    general_match = re.search(general_pattern, line)

    if general_match:
        message = general_match.group(1)

        logger.debug("AdviserRunner message detected",
                    message=message,
                    job_id=job_id,
                    operation="stream_inspection")

        return True

    return False
