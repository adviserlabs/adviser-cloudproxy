from django.apps import AppConfig
from . import process_pool

class ApiConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "api"
    def ready(self):
        _ = process_pool.executor  # Initialize the global pool
        
        # Import authentication schema to register it
        import api.authentication_schema
