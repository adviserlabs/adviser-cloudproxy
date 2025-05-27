#!/usr/bin/env python3
"""
Integration Test Suite for Adviser CloudProxy
"""
import os
import sys
import json
import requests
from datetime import datetime
from typing import Dict, Any, Optional
import unittest
from urllib.parse import urljoin


class IntegrationTestConfig:
    """Configuration for integration tests"""
    def __init__(self):
        self.base_url = os.getenv('INTEGRATION_TEST_URL', 'http://localhost:8000')
        self.test_email = "tim+integration@adviser.sh"
        self.test_password = f"int-test-{datetime.now().strftime('%Y%m%d')}"
        self.test_name = "Integration Test User"
        self.test_organization = "integration-test-org"


class APIClient:
    """HTTP client for making API requests"""
    
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip('/')
        self.session = requests.Session()
        self.access_token = None
    
    def _make_request(self, method: str, endpoint: str, data: Optional[Dict] = None, 
                     headers: Optional[Dict] = None) -> requests.Response:
        """Make HTTP request to API"""
        url = urljoin(f"{self.base_url}/", endpoint.lstrip('/'))
        
        request_headers = {'Content-Type': 'application/json'}
        if headers:
            request_headers.update(headers)
        
        if self.access_token:
            request_headers['Authorization'] = f'Bearer {self.access_token}'
        
        response = self.session.request(
            method=method,
            url=url,
            json=data,
            headers=request_headers
        )
        
        return response
    
    def signup(self, name: str, email: str, password: str, organization: str) -> requests.Response:
        """Sign up a new user"""
        data = {
            "name": name,
            "email": email,
            "password": password,
            "organization": organization
        }
        return self._make_request('POST', '/api/v1/signup/', data)
    
    def login(self, email: str, password: str) -> requests.Response:
        """Login user"""
        data = {
            "email": email,
            "password": password
        }
        return self._make_request('POST', '/api/v1/login/', data)
    
    def auth_check(self) -> requests.Response:
        """Check authentication status"""
        return self._make_request('GET', '/api/auth/')
    
    def set_access_token(self, token: str):
        """Set access token for authenticated requests"""
        self.access_token = token


class BaseIntegrationTest(unittest.TestCase):
    """Base class for integration tests"""
    
    @classmethod
    def setUpClass(cls):
        cls.config = IntegrationTestConfig()
        cls.client = APIClient(cls.config.base_url)
        print(f"Running integration tests against: {cls.config.base_url}")
        print(f"Test email: {cls.config.test_email}")
        print(f"Test password: {cls.config.test_password}")
    
    def assertResponseSuccess(self, response: requests.Response, expected_status: int = 200):
        """Assert response is successful with expected status"""
        try:
            response_data = response.json()
        except:
            response_data = response.text
        
        self.assertEqual(
            response.status_code, 
            expected_status,
            f"Expected status {expected_status}, got {response.status_code}. Response: {response_data}"
        )
    
    def assertResponseError(self, response: requests.Response, expected_status: int):
        """Assert response is an error with expected status"""
        self.assertEqual(response.status_code, expected_status)


class AuthIntegrationTests(BaseIntegrationTest):
    """Integration tests for authentication flow"""
    
    def test_01_signup_with_integration_email(self):
        """Test signup with integration email - should auto-activate"""
        print(f"\n--- Testing signup with integration email ---")
        
        response = self.client.signup(
            name=self.config.test_name,
            email=self.config.test_email,
            password=self.config.test_password,
            organization=self.config.test_organization
        )
        
        # Print response for debugging
        print(f"Signup response status: {response.status_code}")
        try:
            response_data = response.json()
            print(f"Signup response data: {json.dumps(response_data, indent=2)}")
        except:
            print(f"Signup response text: {response.text}")
        
        # Check if user was created (may fail if already exists)
        if response.status_code == 409:
            print("User already exists - this is expected for repeated test runs")
            return
        
        # Should succeed
        self.assertResponseSuccess(response, 200)
        
        # Response should contain user data
        response_data = response.json()
        self.assertIn('user', response_data)
        self.assertEqual(response_data['user']['email'], self.config.test_email)
        self.assertEqual(response_data['user']['status'], 'ACTIVE')
        print("✓ Signup successful with auto-activation")
    
    def test_02_login_with_integration_user(self):
        """Test login with the integration user"""
        print(f"\n--- Testing login with integration user ---")
        
        response = self.client.login(
            email=self.config.test_email,
            password=self.config.test_password
        )
        
        # Print response for debugging
        print(f"Login response status: {response.status_code}")
        try:
            response_data = response.json()
            print(f"Login response data: {json.dumps(response_data, indent=2)}")
        except:
            print(f"Login response text: {response.text}")
        
        self.assertResponseSuccess(response, 200)
        
        # Response should contain tokens
        response_data = response.json()
        self.assertIn('accessToken', response_data)
        self.assertIn('user', response_data)
        self.assertEqual(response_data['user']['email'], self.config.test_email)
        
        # Save access token for further tests
        self.client.set_access_token(response_data['accessToken'])
        print("✓ Login successful")
    
    def test_03_authenticated_request(self):
        """Test making authenticated request"""
        print(f"\n--- Testing authenticated request ---")
        
        # First ensure we're logged in
        login_response = self.client.login(
            email=self.config.test_email,
            password=self.config.test_password
        )
        
        if login_response.status_code == 200:
            login_data = login_response.json()
            self.client.set_access_token(login_data['accessToken'])
        
        # Make authenticated request
        response = self.client.auth_check()
        
        print(f"Auth check response status: {response.status_code}")
        print(f"Auth check response text: {response.text}")
        
        self.assertResponseSuccess(response, 200)
        print("✓ Authenticated request successful")


def add_test_method(test_class, method_name: str, test_function):
    """Dynamically add test method to class"""
    setattr(test_class, method_name, test_function)


class IntegrationTestSuite:
    """Main test suite runner with extensible framework"""
    
    def __init__(self):
        self.config = IntegrationTestConfig()
        self.test_classes = [AuthIntegrationTests]
        self._custom_tests = []
    
    def add_test(self, test_name: str, test_function):
        """Add a custom test function"""
        self._custom_tests.append((test_name, test_function))
    
    def add_test_class(self, test_class):
        """Add a custom test class"""
        self.test_classes.append(test_class)
    
    def run_tests(self, verbosity: int = 2):
        """Run all integration tests"""
        print("="*80)
        print("ADVISER CLOUDPROXY INTEGRATION TEST SUITE")
        print("="*80)
        print(f"Target URL: {self.config.base_url}")
        print(f"Test Email: {self.config.test_email}")
        print(f"Test Password: {self.config.test_password}")
        print("="*80)
        
        # Add custom tests to AuthIntegrationTests class
        for test_name, test_function in self._custom_tests:
            add_test_method(AuthIntegrationTests, f'test_99_{test_name}', test_function)
        
        # Create test suite
        loader = unittest.TestLoader()
        suite = unittest.TestSuite()
        
        # Add all test classes
        for test_class in self.test_classes:
            tests = loader.loadTestsFromTestCase(test_class)
            suite.addTests(tests)
        
        # Run tests
        runner = unittest.TextTestRunner(verbosity=verbosity)
        result = runner.run(suite)
        
        print("\n" + "="*80)
        if result.wasSuccessful():
            print("✅ ALL INTEGRATION TESTS PASSED")
        else:
            print("❌ SOME INTEGRATION TESTS FAILED")
            print(f"Failures: {len(result.failures)}")
            print(f"Errors: {len(result.errors)}")
        print("="*80)
        
        return result.wasSuccessful()


def main():
    """Main entry point"""
    # Set up environment
    if len(sys.argv) > 1:
        os.environ['INTEGRATION_TEST_URL'] = sys.argv[1]
    
    # Create and run test suite
    suite = IntegrationTestSuite()
    
    # Example of adding a custom test
    def custom_health_check(self):
        """Custom test example - health check"""
        response = self.client._make_request('GET', '/api/health/')
        self.assertResponseSuccess(response, 200)
        print("✓ Health check passed")
    
    suite.add_test('health_check', custom_health_check)
    
    # Run all tests
    success = suite.run_tests()
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()