import multiprocessing

# Gunicorn configuration for the AIML Infrastructure Adviser API

# Binding
bind = "0.0.0.0:8000"

# Worker processes
workers = multiprocessing.cpu_count() * 2 + 1
worker_class = "sync"

# Process naming
proc_name = "acp_adviser_api"

# Logging
#accesslog = "-"  # Log to stdout
#errorlog = "-"    # Log to stderr
accesslog = "../acp-access.log"
errorlog = "../acp.log"
loglevel = "info"

# Timeout settings
timeout = 60
keepalive = 5

# Security
limit_request_line = 4096
limit_request_fields = 100
limit_request_field_size = 8190
