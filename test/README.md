# Integration Test Suite

This directory contains an integration test suite for the Adviser CloudProxy service.

## Overview

The integration test suite contains two main test categories:

### API Integration Tests (`integration_tests.py`)
Validates the complete authentication flow:
1. **Signup** with special email handling for integration tests
2. **Login** with the created user
3. **Authenticated requests** to verify the session works

### Logging Integration Tests (`test_logging_integration.py`)
Validates the Loguru logging system:
1. **Logging Setup** - Verifies structured logger configuration
2. **Sensitive Data Filtering** - Tests redaction of API keys, passwords, etc.
3. **Structured Logging** - Tests key-value logging format
4. **Specialized Methods** - Tests API, database, and external service logging
5. **Backward Compatibility** - Ensures existing logging code still works
6. **Environment Configuration** - Tests LOG_LEVEL environment variable
7. **Request ID Integration** - Tests request correlation
8. **Subprocess Output Filtering** - Tests log output filtering

## Special Email Handling

Emails containing both "integration" and "adviser.sh" are automatically set to `ACTIVE` status during signup, bypassing the normal email verification flow. This is specifically designed for automated testing.

**Important Security Note**: Auto-activation only occurs when BOTH environment variables are set:
- `ADVISER_ENV=stage`
- `ADVISER_PHASE=BETA`

This prevents accidental auto-activation in production environments.

## Running Tests

### Quick Start

```bash
# Start the service first (ensure ADVISER_ENV=stage and ADVISER_PHASE=BETA on server)
uv run manage.py runserver

# Run all integration tests (in another terminal)
./run_integration_tests.sh
```

### Custom URL

```bash
# Test against a different environment
./run_integration_tests.sh https://staging.adviser.sh
```

### Manual Execution

```bash
# Run API tests directly with Python
python3 integration_tests.py [URL]

# Run logging tests directly with Python
python3 test_logging_integration.py

# Run both test suites
./run_integration_tests.sh
```

## Test Configuration

The tests use these default values:
- **Email**: `staging+YYYYMMDD@adviser.sh` (where YYYYMMDD is today's date)
- **Password**: `Pwd-YYYYMMDD` (where YYYYMMDD is today's date)
- **Name**: `Integration Test User`
- **Organization**: `integration-test-org`

Override via environment variables:
```bash
# Custom test URL
export INTEGRATION_TEST_URL=https://your-server.com
python3 integration_tests.py
```

**Note**: Auto-activation depends on the server's environment variables (`ADVISER_ENV=stage` and `ADVISER_PHASE=BETA`), not the test client's.

## Adding New Tests

The framework is designed to be easily extensible:

### Method 1: Add to Existing Class

```python
# Add to AuthIntegrationTests class
def test_04_your_new_test(self):
    """Test description"""
    response = self.client._make_request('GET', '/api/your-endpoint/')
    self.assertResponseSuccess(response, 200)
```

### Method 2: Custom Test Function

```python
def main():
    suite = IntegrationTestSuite()

    def your_custom_test(self):
        response = self.client._make_request('GET', '/api/custom/')
        self.assertResponseSuccess(response, 200)

    suite.add_test('your_test_name', your_custom_test)
    suite.run_tests()
```

### Method 3: New Test Class

```python
class YourIntegrationTests(BaseIntegrationTest):
    def test_your_feature(self):
        # Your test code here
        pass

def main():
    suite = IntegrationTestSuite()
    suite.add_test_class(YourIntegrationTests)
    suite.run_tests()
```

## Test Flow

### Basic Authentication Tests (AuthIntegrationTests)
1. **Setup**: Configure test client and credentials
2. **Signup**: Create test user with auto-activation
3. **Login**: Authenticate and get access token
4. **Authenticated Requests**: Test protected endpoints
5. **Cleanup**: Tests are idempotent (can be run multiple times)

### Full Workflow Tests (FullWorkflowIntegrationTests)
Complete end-to-end workflow testing with date-based usernames:

1. **Main User Signup**: `staging+YYYYMMDD@adviser.sh` with password `Pwd-YYYYMMDD`
2. **Main User Login**: Authenticate and get access token
3. **Main User Cluster Creation**: Create cluster with test files
4. **Main User Job Creation**: Run job on the cluster
5. **User Invitation**: Invite `staginginvited+YYYYMMDD@adviser.sh`
6. **Invited User Signup**: Complete signup for invited user
7. **Invited User Login**: Authenticate invited user
8. **Invited User Cluster Creation**: Create second cluster
9. **Invited User Job Creation**: Run job on second cluster
10. **Verification**: Login as main user and verify 2 clusters and 2 jobs exist

**Note**: YYYYMMDD is replaced with the current date (e.g., 20250611). Tests handle repeated runs gracefully - existing users are detected and don't cause failures.

## Expected Output

### API Integration Tests
```
================================================================================
ADVISER CLOUDPROXY INTEGRATION TEST SUITE
================================================================================
Target URL: http://localhost:8000
Test Email: staging+20250611@adviser.sh
Test Password: Pwd-20250611
================================================================================

--- Testing server connectivity ---
Health check response status: 200
✓ API server is running and accessible

--- Testing signup with integration email ---
Signup response status: 200
✓ Signup successful with auto-activation

--- Testing login with integration user ---
Login response status: 200
✓ Login successful

--- Testing authenticated request ---
Auth check response status: 200
✓ Authenticated request successful
```

### Logging Integration Tests
```
================================================================================
LOGURU LOGGING INTEGRATION TEST SUITE
================================================================================
test_01_logging_setup (__main__.LoggingIntegrationTests)
Test that logging is properly configured. ... --- Testing logging setup ---
✓ Logging setup test passed
ok
test_02_sensitive_data_filtering (__main__.LoggingIntegrationTests)
Test that sensitive data is properly filtered. ... --- Testing sensitive data filtering ---
✓ Sensitive data filtering test: 11/13 patterns working
ok
test_03_structured_logging (__main__.LoggingIntegrationTests)
Test structured logging functionality. ... --- Testing structured logging ---
✓ Structured logging test passed
ok
test_04_specialized_logging_methods (__main__.LoggingIntegrationTests)
Test specialized logging methods. ... --- Testing specialized logging methods ---
✓ Specialized logging methods test passed
ok
test_05_backward_compatibility (__main__.LoggingIntegrationTests)
Test backward compatibility with existing logging code. ... --- Testing backward compatibility ---
✓ Backward compatibility test passed
ok
test_06_environment_configuration (__main__.LoggingIntegrationTests)
Test environment variable configuration. ... --- Testing environment configuration ---
✓ Environment configuration test passed
ok
test_07_request_id_integration (__main__.LoggingIntegrationTests)
Test request ID integration with Django middleware. ... --- Testing request ID integration ---
✓ Request ID integration test passed
ok
test_08_filter_subprocess_output (__main__.LoggingIntegrationTests)
Test subprocess output filtering functionality. ... --- Testing subprocess output filtering ---
✓ Subprocess output filtering test passed
ok

================================================================================
✅ ALL LOGGING INTEGRATION TESTS PASSED
================================================================================
```

### Full Workflow Tests
```
Test users: staging+20250611@adviser.sh, staginginvited+20250611@adviser.sh
Test zip file created: /tmp/tmpXXXXXX/test_workdir.zip

--- Testing signup for main user: staging+20250611@adviser.sh ---
Signup response status: 200
✓ Main user signup successful

--- Testing login for main user: staging+20250611@adviser.sh ---
Login response status: 200
✓ Main user login successful

--- Testing cluster creation for main user ---
✓ Cluster creation initiated successfully (or expected failure in test environment)

--- Testing job creation for main user ---
✓ Job creation successful (or expected failure due to dependencies)

--- Testing user invitation: staginginvited+20250611@adviser.sh ---
✓ User invitation sent successfully

--- Testing signup for invited user: staginginvited+20250611@adviser.sh ---
✓ Invited user signup successful

--- Testing login for invited user: staginginvited+20250611@adviser.sh ---
✓ Invited user login successful

--- Testing cluster creation for invited user ---
✓ Invited user cluster creation successful

--- Testing job creation for invited user ---
✓ Invited user job creation successful

--- Testing cluster and job listing for main user ---
Clusters count: 2
Jobs count: 2
✓ Successfully retrieved clusters and jobs for main user

================================================================================
✅ ALL INTEGRATION TESTS PASSED
================================================================================
```

## Error Handling

- **409 Conflict**: User already exists (expected for repeated runs)
- **Connection errors**: Service not running or wrong URL
- **Auth errors**: Invalid credentials or token issues
- **500 errors**: Server-side issues (check logs)

## Dependencies

- `requests`: HTTP client library
- `unittest`: Python testing framework
- Standard library modules: `os`, `sys`, `json`, `datetime`

## Files

- `integration_tests.py`: Main API integration test suite
- `test_logging_integration.py`: Logging system integration tests
- `run_integration_tests.sh`: Convenient test runner script (runs both test suites)
- `README.md`: This documentation

# Manual curl testing

How to manually get auth token then test various API endpoints.

1. Log in and note down access token
1. Get a temporary aws access key by calling adviser backend's endpoint.
   ![](images/access-key.png)
1. Call cluster create endpoint similar to below

```bash
export BEARER_TOKEN=temp_access_token_from_above
export ACCESS_KEY_ID=access_key_id_from_above
export SECRET_ACCESS_KEY=secret_access_key_from_above
export SESSION_TOKEN=session_token_from_above
export WORK_DIR_ZIPFILE=${PWD}/workdir_zipfile.zip

curl -X POST \
  http://localhost:8000/api/v1/cluster/create/ \
  -H "Authorization: Bearer ${BEARER_TOKEN}" \
  -F "cluster_id=2" \
  -F "cluster_name=new_adviser_test_1" \
  -F "cloud=aws" \
  -F "region=us-west-2" \
  -F "instance_type=t2.medium" \
  -F "work_dir=." \
  -F "setup=ls" \
  -F "aws_access_key_id=${ACCESS_KEY_ID}" \
  -F "aws_secret_access_key=${SECRET_ACCESS_KEY}" \
  -F "aws_session_token=${SESSION_TOKEN}" \
  -F "zip_file=@${WORK_DIR_ZIPFILE};type=application/zip"
```

3. Call adviser run similar to below

```bash
export BEARER_TOKEN=temp_access_token_from_above
export ACCESS_KEY_ID=access_key_id_from_above
export SECRET_ACCESS_KEY=secret_access_key_from_above
export SESSION_TOKEN=session_token_from_above

curl -X POST http://localhost:8000/api/job/run/ \
	-H "Authorization: Bearer ${BEARER_TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{
    "cluster_name": "new_adviser_test_1",
    "cloud": "aws",
    "region": "us-west-2",
    "instance_type": "t2.medium",
    "work_dir": ".",
    "aws_access_key_id": "${ACCESS_KEY_ID}",
    "aws_secret_access_key": "${SECRET_ACCESS_KEY}",
    "aws_session_token": "${SESSION_TOKEN}",
    "run_command": "ls"
  }'

```

4. Call cluster delete endpoint similar to below

```bash
export BEARER_TOKEN=temp_access_token_from_above
export ACCESS_KEY_ID=access_key_id_from_above
export SECRET_ACCESS_KEY=secret_access_key_from_above
export SESSION_TOKEN=session_token_from_above
curl -X POST http://localhost:8000/api/v1/cluster/delete/ \
	-H "Authorization: Bearer ${BEARER_TOKEN}" \
-H "Content-Type: application/json" \
-d '{
  "cluster_name": "new_adviser_test_1",
  "aws_credentials": {
    "aws_access_key_id": "${ACCESS_KEY_ID}",
    "aws_secret_access_key": "${SECRET_ACCESS_KEY}",
    "aws_session_token": "${SESSION_TOKEN}"
  }
}'
```
