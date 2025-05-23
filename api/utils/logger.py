import logging
import os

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
        formatter = logging.Formatter(
            '%(levelname).1s %(asctime)s %(filename)s:%(lineno)d] %(message)s',
            datefmt='%m-%d %H:%M:%S'
        )
        handler.setFormatter(formatter)
        logger.propagate = False
        logger.addHandler(handler)

        return logger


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
        "networkx backend defined more than once: nx-loopback"
    ]
    
    line_lower = line.lower().strip()
    for pattern in filter_patterns:
        if pattern.lower() in line_lower:
            # Log the filtered line to server logs
            logger = LoggerSingleton.get_logger()
            logger.info(f"Skypilot stream line filtered from client: {line.strip()}")
            return False
    
    return True