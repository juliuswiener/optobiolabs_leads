#!/usr/bin/env python3
"""
Test script to verify paper-based progress calculation for PubMed scraper
"""

import json
import sys
import time

import requests


def test_paper_progress():
    """Test the paper-based progress calculation"""

    # API endpoint
    base_url = "http://localhost:5001/api/v1/tasks"

    print("🧪 Testing Paper-Based Progress Calculation")
    print("=" * 50)

    # Test parameters - small maxResult for quick testing
    test_params = {
        "task_type": "pubmed",
        "parameters": {
            "maxResult": 5,  # Small number for quick testing
            "maxAgeMonth": 12,
            "query": "optobiolabs",
        },
    }

    try:
        # Start a task
        print("📤 Starting PubMed scraping task...")
        response = requests.post(f"{base_url}/start", json=test_params)

        if response.status_code != 202:
            print(f"❌ Failed to start task: {response.status_code}")
            print(f"Response: {response.text}")
            return False

        task_data = response.json()
        task_id = task_data["task_id"]
        print(f"✅ Task started with ID: {task_id}")

        # Monitor progress
        print("\n📊 Monitoring Progress:")
        print("-" * 30)

        previous_progress = -1
        progress_updates = []

        while True:
            # Get task status
            status_response = requests.get(f"{base_url}/{task_id}/status")

            if status_response.status_code != 200:
                print(f"❌ Failed to get status: {status_response.status_code}")
                break

            status_data = status_response.json()
            current_progress = status_data.get("progress", 0)
            current_step = status_data.get("current_step", "Unknown")
            task_status = status_data.get("status", "unknown")

            # Only show updates when progress changes
            if current_progress != previous_progress:
                print(f"Progress: {current_progress}% - {current_step}")
                progress_updates.append(
                    {
                        "progress": current_progress,
                        "step": current_step,
                        "timestamp": time.time(),
                    }
                )
                previous_progress = current_progress

            # Check if task is complete
            if task_status in ["completed", "failed", "cancelled"]:
                print(f"\n🏁 Task {task_status}")

                if task_status == "completed":
                    result = status_data.get("result", {})
                    articles_found = result.get("articles_found", 0)
                    articles_processed = result.get("articles_processed", 0)
                    print(f"Articles found: {articles_found}")
                    print(f"Articles processed: {articles_processed}")

                    # Verify progress calculation
                    expected_final_progress = 100 if articles_processed > 0 else 0
                    actual_final_progress = current_progress

                    print(f"\n🔍 Progress Verification:")
                    print(f"Expected final progress: {expected_final_progress}%")
                    print(f"Actual final progress: {actual_final_progress}%")

                    if actual_final_progress == expected_final_progress:
                        print("✅ Progress calculation is correct!")
                    else:
                        print("❌ Progress calculation seems incorrect")

                    # Show progress timeline
                    print(f"\n📈 Progress Timeline:")
                    for i, update in enumerate(progress_updates):
                        print(f"  {i+1}. {update['progress']}% - {update['step']}")

                    return True
                else:
                    error = status_data.get("error", "Unknown error")
                    print(f"❌ Task failed: {error}")
                    return False

            time.sleep(2)  # Check every 2 seconds

    except requests.exceptions.ConnectionError:
        print("❌ Could not connect to API server. Make sure it's running on port 5001.")
        return False
    except Exception as e:
        print(f"❌ Error during test: {e}")
        return False


if __name__ == "__main__":
    success = test_paper_progress()
    sys.exit(0 if success else 1)
