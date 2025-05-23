import multiprocessing

# Gunicorn configuration for the AIML Infrastructure Adviser API
# Optimized for long-lived streaming workers (15-30 minute operations)

# Binding
bind = "0.0.0.0:8000"

# Worker processes - using async gevent workers for streaming operations
workers = multiprocessing.cpu_count() + 1
worker_class = "gevent"
worker_connections = 1000

# Process naming
proc_name = "acp_adviser_api"

# Logging
#accesslog = "-"  # Log to stdout
#errorlog = "-"    # Log to stderr
accesslog = "../acp-access.log"
errorlog = "../acp.log"
loglevel = "info"

# Timeout settings for long-lived streaming operations
timeout = 3600          # 60 minutes for request timeout
graceful_timeout = 7200 # 120 minutes for graceful shutdown
keepalive = 5

# Security
limit_request_line = 4096
limit_request_fields = 100
limit_request_field_size = 8190
