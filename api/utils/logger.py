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