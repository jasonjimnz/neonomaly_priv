import requests
import json
import time
from datetime import datetime, timedelta

# Base URL for the API
BASE_URL = "http://localhost:8000/api"

# Test user credentials
TEST_USER = {
    "email": "test@example.com",
    "username": "testuser",
    "password": "testpassword123"
}

# Global variables to store tokens and IDs
access_token = None
refresh_token = None
service_id = None
metric_id = None
batch_id = None

def test_register():
    """Test user registration"""
    global access_token, refresh_token
    
    print("\n=== Testing User Registration ===")
    
    response = requests.post(
        f"{BASE_URL}/auth/register",
        json=TEST_USER
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
    assert response.status_code in [201, 400], "Registration failed"
    
    # If user already exists, test login
    if response.status_code == 400:
        test_login()
    
def test_login():
    """Test user login"""
    global access_token, refresh_token
    
    print("\n=== Testing User Login ===")
    
    response = requests.post(
        f"{BASE_URL}/auth/login",
        data={
            "username": TEST_USER["email"],  # OAuth2 uses username field for email
            "password": TEST_USER["password"]
        }
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
    assert response.status_code == 200, "Login failed"
    
    # Store tokens
    data = response.json()
    access_token = data["access_token"]
    refresh_token = data["refresh_token"]
    
def test_create_service():
    """Test creating a service"""
    global service_id
    
    print("\n=== Testing Create Service ===")
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    service_data = {
        "name": f"Test Service {datetime.now().isoformat()}",
        "description": "A test service for API testing"
    }
    
    response = requests.post(
        f"{BASE_URL}/services",
        json=service_data,
        headers=headers
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
    assert response.status_code == 201, "Service creation failed"
    
    # Store service ID
    service_id = response.json()["id"]
    
def test_list_services():
    """Test listing services"""
    print("\n=== Testing List Services ===")
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    response = requests.get(
        f"{BASE_URL}/services",
        headers=headers
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
    assert response.status_code == 200, "Listing services failed"
    
def test_create_metric():
    """Test creating a metric"""
    global metric_id
    
    print("\n=== Testing Create Metric ===")
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    metric_data = {
        "name": "cpu_usage",
        "description": "CPU usage in percentage",
        "service_id": service_id
    }
    
    response = requests.post(
        f"{BASE_URL}/metrics",
        json=metric_data,
        headers=headers
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
    assert response.status_code == 201, "Metric creation failed"
    
    # Store metric ID
    metric_id = response.json()["id"]
    
def test_list_metrics():
    """Test listing metrics for a service"""
    print("\n=== Testing List Metrics ===")
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    response = requests.get(
        f"{BASE_URL}/metrics/service/{service_id}",
        headers=headers
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
    assert response.status_code == 200, "Listing metrics failed"
    
def test_add_metric_readings():
    """Test adding metric readings"""
    print("\n=== Testing Add Metric Readings ===")
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    # Add multiple readings
    for i in range(10):
        reading_data = {
            "value": 50 + i * 5,  # Increasing values
            "timestamp": (datetime.now() - timedelta(minutes=10-i)).isoformat()
        }
        
        response = requests.post(
            f"{BASE_URL}/metrics/{metric_id}/readings",
            json=reading_data,
            headers=headers
        )
        
        print(f"Reading {i+1} Status Code: {response.status_code}")
        
        assert response.status_code == 201, f"Adding metric reading {i+1} failed"
        
        # Small delay to ensure timestamps are different
        time.sleep(0.1)
    
def test_anomaly_detection():
    """Test anomaly detection"""
    print("\n=== Testing Anomaly Detection ===")
    
    headers = {"Authorization": f"Bearer {access_token}"}
    
    # Add an anomalous reading
    anomaly_reading = {
        "value": 95,  # Much higher value
        "timestamp": datetime.now().isoformat()
    }
    
    response = requests.post(
        f"{BASE_URL}/metrics/{metric_id}/readings",
        json=anomaly_reading,
        headers=headers
    )
    
    print(f"Anomaly Reading Status Code: {response.status_code}")
    
    # Run anomaly detection
    detection_data = {
        "service_id": service_id,
        "metric_name": "cpu_usage",
        "time_window_seconds": 600,
        "sigma_threshold": 2.0
    }
    
    response = requests.post(
        f"{BASE_URL}/metrics/anomaly-detection",
        json=detection_data,
        headers=headers
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
    assert response.status_code == 200, "Anomaly detection failed"
    
def test_token_refresh():
    """Test token refresh"""
    global access_token
    
    print("\n=== Testing Token Refresh ===")
    
    response = requests.post(
        f"{BASE_URL}/auth/refresh",
        json={"refresh_token": refresh_token}
    )
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    
    assert response.status_code == 200, "Token refresh failed"
    
    # Update access token
    access_token = response.json()["access_token"]

def run_tests():
    """Run all tests in sequence"""
    try:
        test_register()
        test_create_service()
        test_list_services()
        test_create_metric()
        test_list_metrics()
        test_add_metric_readings()
        test_anomaly_detection()
        test_token_refresh()
        
        print("\n=== All tests completed successfully! ===")
    except Exception as e:
        print(f"\n=== Test failed: {str(e)} ===")

if __name__ == "__main__":
    run_tests()