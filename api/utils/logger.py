import logging
import os
import re

class ConditionalFormatter(logging.Formatter):
    def format(self, record):
        if record.levelno == logging.DEBUG:
            # Include filename:line for DEBUG
            formatter = logging.Formatter(
                '%(levelname)s %(asctime)s [%(filename)s:%(lineno)d] %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
        else:
            # Exclude filename:line for other levels
            formatter = logging.Formatter(
                '%(levelname)s %(asctime)s %(message)s',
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


def filter_subprocess_output_regex(line: str) -> str:
    """
    Remove regex matches from subprocess output lines while preserving the remainder of the line.
    
    Args:
        line: A line of subprocess output
        
    Returns:
        The line with regex matches removed
    """
    # List of regex patterns to remove from subprocess output
    filter_regexes = [
        r".*?networkx backend defined more than once: nx-loopback.*$",
        r".*?backends\.update\(_get_backends\(\"networkx\.backends\"\)\).*$",
        r"private_skypilot\.sky\.execution:",
        r"-> \~/sky_",
        r"View logs: sky api logs.*$"
    ]
    
    filtered_line = line
    for pattern in filter_regexes:
        filtered_line = re.sub(pattern, "", filtered_line)
    
    return filtered_line


def filter_subprocess_output(line: str) -> bool:
    """
    Filter out unwanted warning messages from subprocess output that streams to clients.
    Server logs will still contain all messages.
    
    Args:
        line: A line of output from subprocess
        
    Returns:
        True if the line should be kept in client stream, False if it should be filtered out
    """
    # List of substrings to filter out from client streams
    filter_patterns = [
        """networkx backend defined more than once: nx-loopback""",
        """backends.update(_get_backends("networkx.backends"))""",
        #"""<sky-payload>""",
    ]
    
    line_lower = line.lower().strip()
    for pattern in filter_patterns:
        if pattern.lower() in line_lower:
            # Log the filtered line to server logs
            logger = LoggerSingleton.get_logger()
            logger.info(f"Skypilot stream line filtered from client: {line.strip()}")
            return False
    
    return True


def filter_log_line_regex(line: str) -> str:
    """
    Remove regex matches from log lines while preserving the remainder of the line.
    
    Args:
        line: A line of log output
        
    Returns:
        The line with regex matches removed
    """
    # List of regex patterns to remove from log lines
    filter_regexes = [
        r"private_skypilot\.sky\.execution:",
        r"View logs: sky api logs.*$"
    ]
    
    filtered_line = line
    for pattern in filter_regexes:
        filtered_line = re.sub(pattern, "", filtered_line)
    
    return filtered_line
