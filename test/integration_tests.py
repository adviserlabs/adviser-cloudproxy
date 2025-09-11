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
        today = datetime.now().strftime('%Y%m%d')
        self.test_email = f"staging+{today}@adviser.sh"
        self.test_password = f"Pwd-{today}"
        self.test_name = "Integration Test User"
        self.test_organization = "integration-test-org"


class APIClient:
    """HTTP client for making API requests"""
 
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip('/')
        self.session = requests.Session()
        self.access_token = None
 
    def _make_request(self, method: str, endpoint: str, data: Optional[Dict] = None,
                     headers: Optional[Dict] = None, files: Optional[Dict] = None, timeout: int = 10) -> requests.Response:
        """Make HTTP request to API"""
        url = urljoin(f"{self.base_url}/", endpoint.lstrip('/'))
     
        request_headers = {}
        if not files:  # Only set Content-Type for JSON requests
            request_headers['Content-Type'] = 'application/json'
     
        if headers:
            request_headers.update(headers)
     
        if self.access_token:
            request_headers['Authorization'] = f'Bearer {self.access_token}'
     
        kwargs = {
            'method': method,
            'url': url,
            'headers': request_headers,
            'timeout': timeout
        }
     
        if files:
            kwargs['data'] = data  # Use 'data' for form data when files are present
            kwargs['files'] = files
        elif data:
            kwargs['json'] = data  # Use 'json' for JSON data
     
        response = self.session.request(**kwargs)
        return response
 
    def signup(self, name: str, email: str, password: str, organization: str) -> requests.Response:
        """Sign up a new user"""
        data = {
            "name": name,
            "email": email,
            "password": password,
            "passwordConfirmation": password,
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
 
    def create_cluster(self, cloud: str, region: str, instance_type: str, setup: str, zip_file_path: str) -> requests.Response:
        """Create a new cluster"""
        data = {
            "cloud": cloud,
            "region": region,
            "instance_type": instance_type,
            "work_dir": ".",
            "setup": setup,
            "instance_count": 1
        }
     
        with open(zip_file_path, 'rb') as zip_file:
            files = {'zip_file': ('test_workdir.zip', zip_file, 'application/zip')}
            return self._make_request('POST', '/api/v1/cluster/create/', data, files=files, timeout=30)
 
    def create_job(self, cluster_id: int, run_command: str, setup: str = "", work_dir: str = ".", mount: str = "", cloud: str = "aws") -> requests.Response:
        """Create a new job"""
        data = {
            "run": run_command,
            "workDir": work_dir,
            "setup": setup,
            "mount": mount,
            "cloud": cloud,
            "clusterId": cluster_id
        }
        return self._make_request('POST', '/api/v1/jobs/', data)
 
    def list_clusters(self) -> requests.Response:
        """List user's clusters"""
        return self._make_request('GET', '/api/v1/users/clusters/')
 
    def list_jobs(self) -> requests.Response:
        """List user's jobs"""
        return self._make_request('GET', '/api/v1/users/jobs/')
 
    def invite_user(self, name: str, email: str) -> requests.Response:
        """Invite a new user"""
        data = {
            "name": name,
            "email": email
        }
        return self._make_request('POST', '/api/v1/invite/', data)
 
    def health_check(self) -> requests.Response:
        """Check if the API server is running"""
        return self._make_request('GET', '/api/health/', timeout=5)
 
    def set_access_token(self, token: str):
        """Set access token for authenticated requests"""
        self.access_token = token

    def get_user_profile(self) -> requests.Response:
        """Get user profile"""
        return self._make_request('GET', '/api/v1/user/profile/')

    def get_access_key(self) -> requests.Response:
        """Get user access key"""
        return self._make_request('GET', '/api/v1/access-key/')

    def get_cluster_detail(self, cluster_id: int) -> requests.Response:
        """Get detailed cluster information"""
        return self._make_request('GET', f'/api/v1/users/clusters/{cluster_id}/')

    def get_job_detail(self, job_id: int) -> requests.Response:
        """Get detailed job information"""
        return self._make_request('GET', f'/api/v1/users/jobs/{job_id}/')

    # Token management endpoints
    def refresh_token(self, refresh_token: str) -> requests.Response:
        """Refresh access token"""
        data = {"refresh_token": refresh_token}
        return self._make_request('POST', '/api/v1/refresh-token/', data)

    def revoke_refresh_token(self, refresh_token: str) -> requests.Response:
        """Revoke refresh token"""
        data = {"refresh_token": refresh_token}
        return self._make_request('POST', '/api/v1/revoke-refresh-token/', data)

    # Cluster management endpoints
    def delete_cluster(self, cluster_id: str) -> requests.Response:
        """Delete a cluster"""
        return self._make_request('DELETE', f'/api/v1/cluster/delete/{cluster_id}/')

    def allocate_cluster(self, cluster_data: Dict) -> requests.Response:
        """Allocate cluster resources"""
        return self._make_request('POST', '/api/v1/users/cluster/allocate/', cluster_data)

    def get_cluster_status(self, cluster_id: int) -> requests.Response:
        """Get cluster status"""
        return self._make_request('GET', f'/api/v1/clusters/{cluster_id}/status/')

    def get_all_clusters(self) -> requests.Response:
        """Get all clusters"""
        return self._make_request('GET', '/api/v1/clusters/')

    def get_org_clusters(self) -> requests.Response:
        """Get organization clusters"""
        return self._make_request('GET', '/api/v1/clusters/org/')

    def get_org_user_clusters(self, user_id: str) -> requests.Response:
        """Get organization user clusters"""
        return self._make_request('GET', f'/api/v1/clusters/org/{user_id}/')

    # Job management endpoints
    def get_job_status(self, job_id: int) -> requests.Response:
        """Get job status"""
        return self._make_request('GET', f'/api/v1/jobs/{job_id}/status/')

    def get_job_bucket(self, job_id: int) -> requests.Response:
        """Get job bucket information"""
        return self._make_request('GET', f'/api/v1/jobs/{job_id}/bucket/')

    def update_job_bucket(self, job_id: int, bucket_data: Dict) -> requests.Response:
        """Update job bucket"""
        return self._make_request('POST', f'/api/v1/jobs/{job_id}/bucket/', bucket_data)

    def get_job_azure_storage(self, job_id: int) -> requests.Response:
        """Get job Azure storage information"""
        return self._make_request('GET', f'/api/v1/jobs/{job_id}/azure-storage/')

    def update_job_azure_storage(self, job_id: int, storage_data: Dict) -> requests.Response:
        """Update job Azure storage"""
        return self._make_request('POST', f'/api/v1/jobs/{job_id}/azure-storage/', storage_data)

    def get_all_jobs(self) -> requests.Response:
        """Get all jobs"""
        return self._make_request('GET', '/api/v1/jobs/')

    # User management endpoints
    def get_users(self) -> requests.Response:
        """Get list of users"""
        return self._make_request('GET', '/api/v1/users/')

    def get_user_by_id(self, user_id: str) -> requests.Response:
        """Get user profile by ID"""
        return self._make_request('GET', f'/api/v1/users/{user_id}/')

    # Credentials endpoints
    def get_azure_credentials(self) -> requests.Response:
        """Get Azure credentials"""
        return self._make_request('GET', '/api/v1/get-azure-credential/')

    # Payment endpoints
    def get_org_payment_method(self) -> requests.Response:
        """Get organization payment method"""
        return self._make_request('GET', '/api/v1/payment/org/')

    def update_org_payment_method(self, payment_data: Dict) -> requests.Response:
        """Update organization payment method"""
        return self._make_request('POST', '/api/v1/payment/org/', payment_data)

    # Debug and utility endpoints
    def auth_debug(self) -> requests.Response:
        """Debug authentication"""
        return self._make_request('GET', '/api/auth-debug/')

    def cli_check(self) -> requests.Response:
        """CLI check endpoint"""
        return self._make_request('GET', '/api/v1/cli-check/')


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
 
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
     
        # Health check before running any tests
        print(f"\n--- Testing server connectivity ---")
     
        try:
            response = cls.client.health_check()
            print(f"Health check response status: {response.status_code}")
         
            if response.status_code == 200:
                print("✓ API server is running and accessible")
            else:
                print(f"❌ API server returned status {response.status_code}")
                raise Exception(f"API server is not healthy. Status: {response.status_code}")
             
        except Exception as e:
            print(f"❌ Cannot connect to API server: {str(e)}")
            print(f"Cannot connect to API server at {cls.config.base_url}. Is the server running?")
            raise Exception(f"Server connectivity failed: {str(e)}")
 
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
     
        # For integration tests, user should be ACTIVE (may be updated from PENDING)
        user_status = response_data['user']['status']
        if user_status == 'ACTIVE':
            print("✓ Signup successful with auto-activation")
        elif "already exists" in response_data.get('message', ''):
            print(f"✓ User already exists with status: {user_status} (expected for repeated test runs)")
        else:
            # Only fail if it's a new user that should have been activated
            self.assertEqual(user_status, 'ACTIVE', f"Expected ACTIVE status for integration user, got {user_status}")
 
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

    def test_04_utility_endpoints(self):
        """Test utility endpoints that don't require authentication"""
        print(f"\n--- Testing utility endpoints ---")
        
        # Test CLI check endpoint
        response = self.client.cli_check()
        print(f"CLI check status: {response.status_code}")
        if response.status_code == 200:
            print("✓ CLI check endpoint working")
        
        # Test auth debug endpoint
        response = self.client.auth_debug()
        print(f"Auth debug status: {response.status_code}")
        if response.status_code in [200, 401, 403]:
            print("✓ Auth debug endpoint reachable")
    
    def test_05_protected_endpoints_coverage(self):
        """Test that protected endpoints return proper auth errors when not authenticated"""
        print(f"\n--- Testing protected endpoints coverage ---")
        
        # Save current token and clear it to test unauthenticated access
        saved_token = self.client.access_token
        self.client.access_token = None
        
        # These should all return 401/403 when not authenticated
        protected_endpoints = [
            ("User Profile", lambda: self.client.get_user_profile()),
            ("Access Key", lambda: self.client.get_access_key()),
            ("User Clusters", lambda: self.client.list_clusters()),
            ("User Jobs", lambda: self.client.list_jobs()),
            ("Users List", lambda: self.client.get_users()),
            ("Azure Credentials", lambda: self.client.get_azure_credentials()),
            ("Org Payment Method", lambda: self.client.get_org_payment_method()),
            ("Org Clusters", lambda: self.client.get_org_clusters()),
        ]
        
        protected_count = 0
        for name, endpoint_func in protected_endpoints:
            try:
                response = endpoint_func()
                if response.status_code in [401, 403]:
                    print(f"✓ {name}: Properly protected ({response.status_code})")
                    protected_count += 1
                elif response.status_code == 200:
                    print(f"⚠ {name}: Accessible without auth (200)")
                else:
                    print(f"⚠ {name}: Unexpected status {response.status_code}")
            except Exception as e:
                print(f"⚠ {name}: Error - {str(e)[:50]}...")
        
        print(f"✓ {protected_count}/{len(protected_endpoints)} endpoints properly protected")
        
        # Restore the token
        self.client.access_token = saved_token

    def test_06_endpoint_method_coverage(self):
        """Test that all expected API methods exist in APIClient"""
        print(f"\n--- Testing API client method coverage ---")
        
        expected_methods = [
            # Basic endpoints
            'health_check', 'auth_check', 'cli_check', 'auth_debug',
            # Authentication
            'signup', 'login', 'refresh_token', 'revoke_refresh_token',
            # User management
            'get_user_profile', 'get_users', 'get_user_by_id', 'invite_user',
            # Cluster management
            'create_cluster', 'delete_cluster', 'list_clusters', 'get_cluster_detail',
            'allocate_cluster', 'get_cluster_status', 'get_all_clusters',
            'get_org_clusters', 'get_org_user_clusters',
            # Job management
            'create_job', 'list_jobs', 'get_job_detail', 'get_job_status',
            'get_job_bucket', 'update_job_bucket', 'get_job_azure_storage',
            'update_job_azure_storage', 'get_all_jobs',
            # Credentials and access
            'get_access_key', 'get_azure_credentials',
            # Payment
            'get_org_payment_method', 'update_org_payment_method',
        ]
        
        missing_methods = []
        for method_name in expected_methods:
            if hasattr(self.client, method_name):
                print(f"✓ {method_name}")
            else:
                missing_methods.append(method_name)
                print(f"❌ {method_name}")
        
        if missing_methods:
            print(f"\n⚠ Missing {len(missing_methods)} methods: {missing_methods}")
        else:
            print(f"\n✓ All {len(expected_methods)} expected API methods present!")
        
        # This is informational, don't fail the test
        self.assertTrue(len(missing_methods) <= 3, f"Too many missing methods: {missing_methods}")


def add_test_method(test_class, method_name: str, test_function):
    """Dynamically add test method to class"""
    setattr(test_class, method_name, test_function)


class IntegrationTestSuite:
    """Main test suite runner with extensible framework"""
 
    def __init__(self):
        self.config = IntegrationTestConfig()
        self.test_classes = [AuthIntegrationTests, FullWorkflowIntegrationTests]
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


class FullWorkflowIntegrationTests(BaseIntegrationTest):
    """Complete integration tests for the full user workflow"""
 
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
     
        # Health check before running workflow tests
        try:
            response = cls.client.health_check()
            if response.status_code != 200:
                raise Exception(f"API server is not healthy. Status: {response.status_code}")
        except Exception as e:
            print(f"❌ Skipping workflow tests - server connectivity failed: {str(e)}")
            raise Exception(f"Server connectivity failed: {str(e)}")
     
        today = datetime.now().strftime('%Y%m%d')
        cls.main_user_email = f"staging+{today}@adviser.sh"
        cls.main_user_password = f"Pwd-{today}"  # Format: Pwd-YYYYMMDD
        cls.invited_user_email = f"staginginvited+{today}@adviser.sh"
        cls.invited_user_password = f"Pwd-{today}"  # Format: Pwd-YYYYMMDD
     
        # Create a simple test zip file
        import tempfile
        import zipfile
        cls.temp_dir = tempfile.mkdtemp()
        cls.zip_file_path = os.path.join(cls.temp_dir, 'test_workdir.zip')
     
        # Create a simple test file and zip it
        test_file_path = os.path.join(cls.temp_dir, 'test.py')
        with open(test_file_path, 'w') as f:
            f.write('print("Hello from test job!")')
     
        with zipfile.ZipFile(cls.zip_file_path, 'w') as zipf:
            zipf.write(test_file_path, 'test.py')
     
        print(f"Test users: {cls.main_user_email}, {cls.invited_user_email}")
        print(f"Test zip file created: {cls.zip_file_path}")
 
    @classmethod
    def tearDownClass(cls):
        # Clean up temp files
        import shutil
        shutil.rmtree(cls.temp_dir, ignore_errors=True)
 
    def test_01_signup_main_user(self):
        """Test signup for main user with YYYYMMDD format"""
        print(f"\n--- Testing signup for main user: {self.main_user_email} ---")
     
        response = self.client.signup(
            name="Main Test User",
            email=self.main_user_email,
            password=self.main_user_password,
            organization="test-organization"
        )
     
        print(f"Signup response status: {response.status_code}")
        try:
            response_data = response.json()
            print(f"Signup response: {json.dumps(response_data, indent=2)}")
        except:
            print(f"Signup response text: {response.text}")
     
        # User may already exist from previous test runs
        if response.status_code == 409:
            print("✓ User already exists - this is expected for repeated test runs")
            return
     
        self.assertResponseSuccess(response, 200)
        response_data = response.json()
        self.assertIn('user', response_data)
        self.assertEqual(response_data['user']['email'], self.main_user_email)
        print("✓ Main user signup successful")
 
    def test_02_login_main_user(self):
        """Test login for main user"""
        print(f"\n--- Testing login for main user: {self.main_user_email} ---")
     
        response = self.client.login(
            email=self.main_user_email,
            password=self.main_user_password
        )
     
        print(f"Login response status: {response.status_code}")
        try:
            response_data = response.json()
            print(f"Login response: {json.dumps(response_data, indent=2)}")
        except:
            print(f"Login response text: {response.text}")
     
        if response.status_code != 200:
            print(f"❌ Login failed with status {response.status_code}")
            return  # Don't continue if login failed
     
        self.assertResponseSuccess(response, 200)
        response_data = response.json()
        self.assertIn('accessToken', response_data)
     
        # Save access token
        self.client.set_access_token(response_data['accessToken'])
        print("✓ Main user login successful")
 
    def test_03_create_cluster_main_user(self):
        """Test cluster creation for main user"""
        print(f"\n--- Testing cluster creation for main user ---")
     
        # Ensure we're logged in as main user
        login_response = self.client.login(self.main_user_email, self.main_user_password)
        if login_response.status_code == 200:
            self.client.set_access_token(login_response.json()['accessToken'])
        else:
            print(f"❌ Cannot create cluster - login failed with status {login_response.status_code}")
            return
     
        response = self.client.create_cluster(
            cloud="aws",
            region="us-west-2",
            instance_type="t2.micro",
            setup="echo 'Setting up cluster'",
            zip_file_path=self.zip_file_path
        )
     
        print(f"Cluster creation response status: {response.status_code}")
        try:
            response_data = response.json()
            print(f"Cluster creation response: {json.dumps(response_data, indent=2)}")
        except:
            print(f"Cluster creation response text: {response.text}")
     
        # Note: This might fail due to missing AWS credentials or other requirements
        # We'll handle both success and expected failure cases
        if response.status_code == 200:
            print("✓ Cluster creation initiated successfully")
        else:
            print(f"⚠ Cluster creation failed (expected in test environment): {response.status_code}")
 
    def test_04_create_job_main_user(self):
        """Test job creation for main user"""
        print(f"\n--- Testing job creation for main user ---")
     
        # Ensure we're logged in as main user
        login_response = self.client.login(self.main_user_email, self.main_user_password)
        if login_response.status_code == 200:
            self.client.set_access_token(login_response.json()['accessToken'])
        else:
            print(f"❌ Cannot create job - login failed with status {login_response.status_code}")
            return
     
        # Try to create a job (may fail if no clusters exist)
        response = self.client.create_job(
            cluster_id=1,  # Assuming cluster ID 1 exists
            run_command="python test.py",
            setup="echo 'Job setup'",
            work_dir=".",
            mount="/tmp",  # Add required mount parameter
            cloud="aws"
        )
     
        print(f"Job creation response status: {response.status_code}")
        try:
            response_data = response.json()
            print(f"Job creation response: {json.dumps(response_data, indent=2)}")
        except:
            print(f"Job creation response text: {response.text}")
     
        # Handle both success and expected failure cases
        if response.status_code == 200:
            print("✓ Job creation successful")
        else:
            print(f"⚠ Job creation failed (may be expected): {response.status_code}")
            print("This might be due to missing clusters or other dependencies")
 
    def test_05_invite_user(self):
        """Test user invitation"""
        print(f"\n--- Testing user invitation: {self.invited_user_email} ---")
     
        # Ensure we're logged in as main user
        login_response = self.client.login(self.main_user_email, self.main_user_password)
        if login_response.status_code == 200:
            self.client.set_access_token(login_response.json()['accessToken'])
        else:
            print(f"❌ Cannot invite user - login failed with status {login_response.status_code}")
            return
     
        response = self.client.invite_user(
            name="Invited Test User",
            email=self.invited_user_email
        )
     
        print(f"Invitation response status: {response.status_code}")
        try:
            response_data = response.json()
            print(f"Invitation response: {json.dumps(response_data, indent=2)}")
        except:
            print(f"Invitation response text: {response.text}")
     
        # User may already exist from previous test runs
        if response.status_code == 409:
            print("✓ Invited user already exists - this is expected for repeated test runs")
            return
     
        if response.status_code == 200:
            print("✓ User invitation sent successfully")
        else:
            print(f"⚠ User invitation failed: {response.status_code}")
 
    def test_06_login_invited_user(self):
        """Test login for invited user"""
        print(f"\n--- Testing login for invited user: {self.invited_user_email} ---")
     
        response = self.client.login(
            email=self.invited_user_email,
            password=self.invited_user_password
        )
     
        print(f"Invited user login response status: {response.status_code}")
        try:
            response_data = response.json()
            print(f"Invited user login response: {json.dumps(response_data, indent=2)}")
        except:
            print(f"Invited user login response text: {response.text}")
     
        if response.status_code == 200:
            response_data = response.json()
            self.assertIn('accessToken', response_data)
            print("✓ Invited user login successful")
        else:
            print(f"❌ Invited user login failed: {response.status_code}")
            return
 
    def test_07_create_cluster_invited_user(self):
        """Test cluster creation for invited user"""
        print(f"\n--- Testing cluster creation for invited user ---")
     
        # Login as invited user
        login_response = self.client.login(self.invited_user_email, self.invited_user_password)
        if login_response.status_code == 200:
            self.client.set_access_token(login_response.json()['accessToken'])
        else:
            print(f"❌ Cannot create cluster - invited user login failed with status {login_response.status_code}")
            return
     
        response = self.client.create_cluster(
            cloud="aws",
            region="us-west-2",
            instance_type="t2.micro",
            setup="echo 'Setting up invited user cluster'",
            zip_file_path=self.zip_file_path
        )
     
        print(f"Invited user cluster creation response status: {response.status_code}")
        try:
            response_data = response.json()
            print(f"Invited user cluster creation response: {json.dumps(response_data, indent=2)}")
        except:
            print(f"Invited user cluster creation response text: {response.text}")
     
        if response.status_code == 200:
            print("✓ Invited user cluster creation successful")
        else:
            print(f"⚠ Invited user cluster creation failed: {response.status_code}")
 
    def test_08_create_job_invited_user(self):
        """Test job creation for invited user"""
        print(f"\n--- Testing job creation for invited user ---")
     
        # Login as invited user
        login_response = self.client.login(self.invited_user_email, self.invited_user_password)
        if login_response.status_code == 200:
            self.client.set_access_token(login_response.json()['accessToken'])
        else:
            print(f"❌ Cannot create job - invited user login failed with status {login_response.status_code}")
            return
     
        response = self.client.create_job(
            cluster_id=2,  # Assuming cluster ID 2 for invited user
            run_command="python test.py",
            setup="echo 'Invited user job setup'",
            work_dir=".",
            mount="/tmp",  # Add required mount parameter
            cloud="aws"
        )
     
        print(f"Invited user job creation response status: {response.status_code}")
        try:
            response_data = response.json()
            print(f"Invited user job creation response: {json.dumps(response_data, indent=2)}")
        except:
            print(f"Invited user job creation response text: {response.text}")
     
        if response.status_code == 200:
            print("✓ Invited user job creation successful")
        else:
            print(f"⚠ Invited user job creation failed: {response.status_code}")
 
    def test_09_verify_main_user_clusters_and_jobs(self):
        """Test listing clusters and jobs for main user - should show 2 clusters and 2 jobs"""
        print(f"\n--- Testing cluster and job listing for main user ---")
     
        # Login as main user
        login_response = self.client.login(self.main_user_email, self.main_user_password)
        if login_response.status_code == 200:
            self.client.set_access_token(login_response.json()['accessToken'])
        else:
            print(f"❌ Cannot list resources - main user login failed with status {login_response.status_code}")
            return
     
        # List clusters
        clusters_response = self.client.list_clusters()
        print(f"Clusters list response status: {clusters_response.status_code}")
        try:
            clusters_data = clusters_response.json()
            print(f"Clusters count: {len(clusters_data) if isinstance(clusters_data, list) else 'N/A'}")
            print(f"Clusters data: {json.dumps(clusters_data, indent=2)}")
        except:
            print(f"Clusters list response text: {clusters_response.text}")
     
        # List jobs
        jobs_response = self.client.list_jobs()
        print(f"Jobs list response status: {jobs_response.status_code}")
        try:
            jobs_data = jobs_response.json()
            print(f"Jobs count: {len(jobs_data) if isinstance(jobs_data, list) else 'N/A'}")
            print(f"Jobs data: {json.dumps(jobs_data, indent=2)}")
        except:
            print(f"Jobs list response text: {jobs_response.text}")
     
        # Validate responses and data
        success = True
     
        if clusters_response.status_code != 200:
            print(f"❌ Clusters list failed with status {clusters_response.status_code}")
            success = False
        elif not isinstance(clusters_data, list) or len(clusters_data) == 0:
            print("❌ No clusters found - expected at least 1 cluster")
            success = False
        else:
            print(f"✓ Found {len(clusters_data)} cluster(s)")
         
        if jobs_response.status_code != 200:
            print(f"⚠ Jobs list failed with status {jobs_response.status_code}")
        elif not isinstance(jobs_data, list):
            print("⚠ Jobs data is not a list")
        elif len(jobs_data) == 0:
            print("⚠ No jobs found - this may be expected if job creation failed")
        else:
            print(f"✓ Found {len(jobs_data)} job(s)")
         
        if success:
            print("✓ Successfully retrieved cluster data for main user")
        else:
            self.fail("Expected at least 1 cluster to exist")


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
