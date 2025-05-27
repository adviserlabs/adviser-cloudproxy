# Integration Test Suite

This directory contains an integration test suite for the Adviser CloudProxy service.

## Overview

The integration test suite validates the complete authentication flow:
1. **Signup** with special email handling for integration tests
2. **Login** with the created user
3. **Authenticated requests** to verify the session works

## Special Email Handling

Emails containing both "integration" and "adviser.sh" are automatically set to `ACTIVE` status during signup, bypassing the normal email verification flow. This is specifically designed for automated testing.

**Important Security Note**: Auto-activation only occurs when BOTH environment variables are set:
- `ADVISER_ENV=stage`
- `PHASE=BETA`

This prevents accidental auto-activation in production environments.

## Running Tests

### Quick Start

```bash
# Start the service first (ensure ADVISER_ENV=stage and PHASE=BETA on server)
python manage.py runserver

# Run integration tests (in another terminal)
./run_integration_tests.sh
```

### Custom URL

```bash
# Test against a different environment
./run_integration_tests.sh https://staging.adviser.sh
```

### Manual Execution

```bash
# Run tests directly with Python
python3 integration_tests.py [URL]
```

## Test Configuration

The tests use these default values:
- **Email**: `tim+integration@adviser.sh`
- **Password**: `int-test-YYYYMMDD` (where YYYYMMDD is today's date)
- **Name**: `Integration Test User`
- **Organization**: `integration-test-org`

Override via environment variables:
```bash
# Custom test URL
export INTEGRATION_TEST_URL=https://your-server.com
python3 integration_tests.py
```

**Note**: Auto-activation depends on the server's environment variables (`ADVISER_ENV=stage` and `PHASE=BETA`), not the test client's.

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

1. **Setup**: Configure test client and credentials
2. **Signup**: Create test user with auto-activation
3. **Login**: Authenticate and get access token
4. **Authenticated Requests**: Test protected endpoints
5. **Cleanup**: Tests are idempotent (can be run multiple times)

## Expected Output

```
================================================================================
ADVISER CLOUDPROXY INTEGRATION TEST SUITE
================================================================================
Target URL: http://localhost:8000
Test Email: tim+integration@adviser.sh
Test Password: int-test-20250526
================================================================================

--- Testing signup with integration email ---
Signup response status: 200
✓ Signup successful with auto-activation

--- Testing login with integration user ---
Login response status: 200
✓ Login successful

--- Testing authenticated request ---
Auth check response status: 200
✓ Authenticated request successful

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

- `integration_tests.py`: Main test suite
- `run_integration_tests.sh`: Convenient test runner script
- `INTEGRATION_TESTS.md`: This documentation