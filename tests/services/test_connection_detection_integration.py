#!/usr/bin/env python3
"""
Test script for Connection Detection integration with task management system.
"""

import json
import sys
import time

import requests


def test_connection_detection_integration():
    """Test the Connection Detection task integration"""

    # API endpoint
    base_url = "http://localhost:5000/api/tasks"

    print("🔗 Testing Connection Detection Integration")
    print("=" * 50)

    # Test parameters
    test_params = {
        "task_type": "connection_detection",
        "parameters": {
            "batchSize": 50,
            "maxBatches": 2,
            "confidenceThreshold": 0.75,
            "connectionTypes": ["colleague", "coauthor"],
            "maxPersonnel": 100,
        },
    }

    try:
        # Start Connection Detection task
        print("1. Starting Connection Detection task...")
        response = requests.post(f"{base_url}/start", json=test_params)

        if response.status_code == 202:
            print("✅ Task started successfully!")
            task_data = response.json()
            task_id = task_data.get("task_id")
            print(f"   Task ID: {task_id}")
        else:
            print(f"❌ Failed to start task: {response.status_code}")
            print(f"   Response: {response.text}")
            return False

        # Monitor task progress
        print("\n2. Monitoring task progress...")
        start_time = time.time()
        timeout = 300  # 5 minutes timeout

        while time.time() - start_time < timeout:
            # Get task status
            status_response = requests.get(f"{base_url}/{task_id}/status")

            if status_response.status_code == 200:
                status_data = status_response.json()
                status = status_data.get("status")
                progress = status_data.get("progress", 0)
                current_step = status_data.get("current_step", "")

                print(
                    f"   Status: {status} | Progress: {progress}% | Step: {current_step}"
                )

                if status in ["completed", "failed", "cancelled"]:
                    print(f"\n3. Task finished with status: {status}")

                    if status == "completed":
                        result = status_data.get("result", {})
                        print("✅ Connection Detection completed successfully!")
                        print(
                            f"   Personnel processed: {result.get('personnel_processed', 0)}"
                        )
                        print(
                            f"   Connections detected: {result.get('connections_detected', 0)}"
                        )
                        print(
                            f"   Connections stored: {result.get('connections_stored', 0)}"
                        )
                        print(
                            f"   Batches processed: {result.get('batches_processed', 0)}"
                        )
                        return True

                    elif status == "failed":
                        error = status_data.get("error", "Unknown error")
                        print(f"❌ Task failed: {error}")
                        return False

                    elif status == "cancelled":
                        print("🛑 Task was cancelled")
                        return False

                time.sleep(5)  # Wait 5 seconds before next check
            else:
                print(f"❌ Failed to get task status: {status_response.status_code}")
                return False

        print("⏰ Task timeout - stopping monitoring")
        return False

    except requests.exceptions.ConnectionError:
        print(
            "❌ Connection error: Make sure the API server is running on localhost:5000"
        )
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False


def test_parameter_validation():
    """Test Connection Detection parameter validation"""

    base_url = "http://localhost:5000/api/tasks"

    print("\n🔍 Testing Parameter Validation")
    print("=" * 50)

    # Test cases for parameter validation
    test_cases = [
        {
            "name": "Invalid batchSize (too large)",
            "params": {
                "task_type": "connection_detection",
                "parameters": {"batchSize": 2000},  # Should fail (max 1000)
            },
            "should_fail": True,
        },
        {
            "name": "Invalid confidenceThreshold (out of range)",
            "params": {
                "task_type": "connection_detection",
                "parameters": {"confidenceThreshold": 1.5},  # Should fail (max 1.0)
            },
            "should_fail": True,
        },
        {
            "name": "Invalid connectionTypes (not array)",
            "params": {
                "task_type": "connection_detection",
                "parameters": {
                    "connectionTypes": "invalid"
                },  # Should fail (must be array)
            },
            "should_fail": True,
        },
        {
            "name": "Valid minimal parameters",
            "params": {
                "task_type": "connection_detection",
                "parameters": {"batchSize": 10},
            },
            "should_fail": False,
        },
    ]

    try:
        for test_case in test_cases:
            print(f"\nTesting: {test_case['name']}")

            response = requests.post(f"{base_url}/start", json=test_case["params"])

            if test_case["should_fail"]:
                if response.status_code == 400:
                    print("✅ Correctly rejected invalid parameters")
                    error_data = response.json()
                    print(f"   Error: {error_data.get('error', 'No error message')}")
                else:
                    print(
                        f"❌ Should have failed but got status: {response.status_code}"
                    )
                    return False
            else:
                if response.status_code == 202:
                    print("✅ Correctly accepted valid parameters")
                    # Cancel the task immediately to avoid running it
                    task_data = response.json()
                    task_id = task_data.get("task_id")
                    cancel_response = requests.post(f"{base_url}/{task_id}/cancel")
                    if cancel_response.status_code == 200:
                        print("   Task cancelled successfully")
                else:
                    print(
                        f"❌ Should have succeeded but got status: {response.status_code}"
                    )
                    print(f"   Response: {response.text}")
                    return False

        print("\n✅ All parameter validation tests passed!")
        return True

    except requests.exceptions.ConnectionError:
        print(
            "❌ Connection error: Make sure the API server is running on localhost:5000"
        )
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False


def main():
    """Main test function"""

    print("🧪 Connection Detection Integration Test Suite")
    print("=" * 60)

    # Test parameter validation first
    if not test_parameter_validation():
        print("\n❌ Parameter validation tests failed!")
        sys.exit(1)

    # Test the full integration
    if not test_connection_detection_integration():
        print("\n❌ Integration test failed!")
        sys.exit(1)

    print(
        "\n🎉 All tests passed! Connection Detection integration is working correctly."
    )


if __name__ == "__main__":
    main()
