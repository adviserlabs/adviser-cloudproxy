import logging
import os
import re

class ConditionalFormatter(logging.Formatter):
    def format(self, record):
        # Get request ID if available
        request_id_suffix = ""
        try:
            # Import here to avoid circular imports
            from ..middleware import get_current_request_id
            request_id = get_current_request_id()
            if request_id:
                request_id_suffix = f" (req:{request_id})"
        except ImportError:
            pass

        if record.levelno == logging.DEBUG:
            # Include filename:line for DEBUG
            formatter = logging.Formatter(
                f'%(levelname)s %(asctime)s [%(filename)s:%(lineno)d] %(message)s{request_id_suffix}',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
        else:
            # Exclude filename:line for other levels
            formatter = logging.Formatter(
                f'%(levelname)s %(asctime)s %(message)s{request_id_suffix}',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
        return formatter.format(record)

class LoggerSingleton:
    _instance = None

    @staticmethod
    def get_logger():
        if LoggerSingleton._instance is None:
            LoggerSingleton()
        return LoggerSingleton._instance

    def __init__(self):
        if LoggerSingleton._instance is not None:
            raise Exception("This class is a singleton!")
        else:
            LoggerSingleton._instance = self._init_logger()

    def _init_logger(self):
        # Create a custom logger
        logger = logging.getLogger('adviser_logger')

        # Create handlers
        handler = logging.StreamHandler()

        if os.getenv('LOG_LEVEL') == "DEBUG":
            logger.setLevel(logging.DEBUG)
            handler.setLevel(logging.DEBUG)
        else:
            logger.setLevel(logging.INFO)
            handler.setLevel(logging.INFO)

        # Create formatter and add it to the handler
        formatter = ConditionalFormatter()
        handler.setFormatter(formatter)
        logger.propagate = False
        logger.addHandler(handler)

        return logger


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
