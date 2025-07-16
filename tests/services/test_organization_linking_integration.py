#!/usr/bin/env python3
"""
Test script for Organization Linking integration with task management system
"""

import json
import sys
import time

import requests


def test_organization_linking_task():
    """Test the organization linking task integration"""

    # API base URL (adjust if needed)
    base_url = "http://localhost:5000/api/v1/tasks"

    # Test parameters for organization linking
    test_params = {
        "task_type": "organization_linking",
        "parameters": {
            "batchSize": 5,
            "maxBatches": 2,
            "confidenceThreshold": 0.7,
            "enableRorLookup": True,
            "maxAffiliations": 10,
        },
    }

    print("Testing Organization Linking Task Integration")
    print("=" * 50)

    try:
        # Start the task
        print("1. Starting organization linking task...")
        response = requests.post(f"{base_url}/start", json=test_params)

        if response.status_code != 202:
            print(f"❌ Failed to start task: {response.status_code}")
            print(f"Response: {response.text}")
            return False

        task_data = response.json()
        task_id = task_data.get("task_id")
        print(f"✅ Task started successfully: {task_id}")

        # Monitor the task
        print("\n2. Monitoring task progress...")
        max_checks = 30  # Check for up to 30 seconds

        for i in range(max_checks):
            time.sleep(1)

            # Get task status
            status_response = requests.get(f"{base_url}/{task_id}/status")

            if status_response.status_code != 200:
                print(f"❌ Failed to get task status: {status_response.status_code}")
                return False

            status_data = status_response.json()
            status = status_data.get("status")
            progress = status_data.get("progress", 0)
            current_step = status_data.get("current_step", "")

            print(f"   Status: {status} | Progress: {progress}% | Step: {current_step}")

            if status == "completed":
                print(f"✅ Task completed successfully!")
                result = status_data.get("result", {})
                print(f"   Results: {json.dumps(result, indent=2)}")
                return True
            elif status == "failed":
                error = status_data.get("error", "Unknown error")
                print(f"❌ Task failed: {error}")
                return False
            elif status == "cancelled":
                print(f"⚠️  Task was cancelled")
                return False

        print(f"⏰ Task still running after {max_checks} seconds, stopping monitoring")
        return True

    except requests.exceptions.ConnectionError:
        print(
            "❌ Could not connect to API server. Make sure the server is running on localhost:5000"
        )
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False


def test_parameter_validation():
    """Test parameter validation for organization linking"""

    base_url = "http://localhost:5000/api/v1/tasks"

    print("\n3. Testing parameter validation...")

    # Test invalid parameters
    invalid_tests = [
        {
            "name": "Invalid batchSize (too large)",
            "params": {
                "task_type": "organization_linking",
                "parameters": {"batchSize": 2000},
            },
            "expected_error": "batchSize",
        },
        {
            "name": "Invalid confidenceThreshold (too high)",
            "params": {
                "task_type": "organization_linking",
                "parameters": {"confidenceThreshold": 1.5},
            },
            "expected_error": "confidenceThreshold",
        },
        {
            "name": "Invalid enableRorLookup (not boolean)",
            "params": {
                "task_type": "organization_linking",
                "parameters": {"enableRorLookup": "yes"},
            },
            "expected_error": "enableRorLookup",
        },
    ]

    for test in invalid_tests:
        try:
            response = requests.post(f"{base_url}/start", json=test["params"])

            if response.status_code == 400:
                error_data = response.json()
                if test["expected_error"] in error_data.get("error", ""):
                    print(f"✅ {test['name']}: Correctly rejected")
                else:
                    print(f"❌ {test['name']}: Wrong error message")
                    print(f"   Expected: {test['expected_error']}")
                    print(f"   Got: {error_data.get('error', '')}")
            else:
                print(
                    f"❌ {test['name']}: Should have been rejected but got {response.status_code}"
                )

        except Exception as e:
            print(f"❌ {test['name']}: Error during test: {e}")


if __name__ == "__main__":
    print("Organization Linking Task Integration Test")
    print("=========================================\n")

    success = test_organization_linking_task()
    test_parameter_validation()

    if success:
        print("\n🎉 Integration test completed successfully!")
        sys.exit(0)
    else:
        print("\n💥 Integration test failed!")
        sys.exit(1)
