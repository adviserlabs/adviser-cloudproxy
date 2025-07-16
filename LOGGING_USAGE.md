# Loguru Structured Logging Usage Guide

## Overview

This codebase now uses Loguru for structured logging with built-in sensitive data filtering. The logging system provides better observability, searchability, and monitoring capabilities.

## Basic Usage

### Import and Setup

```python
from api.utils.logger import get_structured_logger

# Get the structured logger instance
logger = get_structured_logger()
```

### Basic Logging

```python
# Simple message
logger.info("User login successful")

# With structured data
logger.info("User login successful", 
            user_id="user123", 
            endpoint="/api/login", 
            duration_ms=150.5)

# Different log levels
logger.debug("Debug information", component="auth", action="validate_token")
logger.info("Information message", operation="user_creation")
logger.warning("Warning message", issue="rate_limit_approaching")
logger.error("Error occurred", error_code="AUTH_001", severity="high")
logger.critical("Critical issue", system="database", status="down")
```

### Exception Logging

```python
try:
    # Some operation
    result = risky_operation()
except Exception as e:
    logger.exception("Operation failed", 
                    operation="risky_operation", 
                    user_id="user123",
                    error_type=type(e).__name__)
```

## Specialized Logging Methods

### API Request/Response Logging

```python
# Log API requests
logger.log_api_request("POST", "/api/users", 
                      user_id="user123", 
                      ip="192.168.1.1")

# Log API responses  
logger.log_api_response("POST", "/api/users", 
                       status_code=201, 
                       duration_ms=89.5,
                       user_id="user123")
```

### Database Query Logging

```python
logger.log_database_query("SELECT", "users", 
                         duration_ms=25.3, 
                         rows_affected=1,
                         user_id="user123")
```

### External Service Calls

```python
logger.log_external_service_call("stripe", "/v1/customers", "POST", 
                                 200, 250.7, 
                                 customer_id="cus_123")
```

## Sensitive Data Filtering

The logging system automatically filters sensitive data including:

- **API Keys and Tokens**: `API_KEY=abc123` → `API_KEY=***REDACTED***`
- **AWS Credentials**: `AKIA1234567890123456` → `***REDACTED_AWS_ACCESS_KEY***`
- **Bearer Tokens**: `Bearer abc123` → `Bearer ***REDACTED***`
- **Credit Card Numbers**: `4111-1111-1111-1111` → `***REDACTED_CC***`
- **Database URLs**: `postgres://user:pass@host` → `postgres://***REDACTED***:***REDACTED***@host`
- **JWT Tokens**: `eyJhbGciOiJIUzI1NiI...` → `***REDACTED_JWT***`
- **SSH Keys**: `-----BEGIN RSA PRIVATE KEY-----` → `***REDACTED_SSH_KEY***`
- **Email Addresses**: `user_email=john@example.com` → `user_email=***REDACTED_EMAIL***`

## Best Practices

### 1. Use Structured Data

❌ **Don't do this:**
```python
logger.info(f"User {user_id} created order {order_id} for ${amount}")
```

✅ **Do this:**
```python
logger.info("User created order", 
            user_id=user_id, 
            order_id=order_id, 
            amount=amount)
```

### 2. Include Relevant Context

```python
# Good context for debugging
logger.error("Payment processing failed", 
            user_id=user_id,
            order_id=order_id,
            payment_method="stripe",
            error_code="CARD_DECLINED",
            amount=amount,
            currency="USD")
```

### 3. Use Appropriate Log Levels

- **DEBUG**: Detailed information for debugging
- **INFO**: General information about system operation
- **WARNING**: Something unexpected happened but system continues
- **ERROR**: Error occurred, function failed
- **CRITICAL**: Serious error, system may be unable to continue

## Configuration

### Environment Variables

- `LOG_LEVEL`: Set to `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`
- `LOG_FILE`: Optional file path for log output

## Migration from Standard Logging

### Old Code
```python
from api.utils.logger import LoggerSingleton

logger = LoggerSingleton.get_logger()
logger.info(f"User {user_id} logged in from {ip}")
```

### New Code
```python
from api.utils.logger import get_structured_logger

logger = get_structured_logger()
logger.info("User logged in", user_id=user_id, ip=ip)
```

### Backward Compatibility

The old `LoggerSingleton` still works but uses the new Loguru backend:

```python
# This still works but is not recommended
from api.utils.logger import LoggerSingleton
logger = LoggerSingleton.get_logger()
logger.info("This works but doesn't provide structured logging benefits")
```

