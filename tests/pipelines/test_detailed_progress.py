#!/usr/bin/env python3
"""
Detailed test for paper-by-paper progress tracking
"""

import json
import sys
import time

import requests


def test_detailed_progress():
    """Test detailed paper-by-paper progress tracking"""

    base_url = "http://localhost:5001/api/v1/tasks"

    print("🔍 Testing Detailed Paper-by-Paper Progress")
    print("=" * 50)

    # Test with smaller batch for detailed tracking
    test_params = {
        "task_type": "pubmed",
        "parameters": {
            "maxResult": 10,  # Small batch for detailed progress
            "maxAgeMonth": 6,
            "query": "optobiolabs",
        },
    }

    try:
        print("📤 Starting PubMed scraping task...")
        response = requests.post(f"{base_url}/start", json=test_params)

        if response.status_code != 202:
            print(f"❌ Failed to start task: {response.status_code}")
            print(f"Response: {response.text}")
            return False

        task_data = response.json()
        task_id = task_data["task_id"]
        print(f"✅ Task started with ID: {task_id}")
        print(f"Expected max articles: {test_params['parameters']['maxResult']}")

        # Monitor progress with higher frequency
        print("\n📊 Detailed Progress Monitoring:")
        print("-" * 40)

        all_updates = []
        last_progress = -1

        while True:
            status_response = requests.get(f"{base_url}/{task_id}/status")

            if status_response.status_code != 200:
                print(f"❌ Failed to get status: {status_response.status_code}")
                break

            status_data = status_response.json()
            current_progress = status_data.get("progress", 0)
            current_step = status_data.get("current_step", "Unknown")
            task_status = status_data.get("status", "unknown")
            timestamp = time.strftime("%H:%M:%S")

            # Capture all updates, even if progress hasn't changed
            update_info = {
                "timestamp": timestamp,
                "progress": current_progress,
                "step": current_step,
                "status": task_status,
            }
            all_updates.append(update_info)

            # Show progress changes
            if current_progress != last_progress:
                print(f"{timestamp} - {current_progress}% - {current_step}")
                last_progress = current_progress

            # Check if task is complete
            if task_status in ["completed", "failed", "cancelled"]:
                print(f"\n🏁 Task {task_status} at {timestamp}")

                if task_status == "completed":
                    result = status_data.get("result", {})
                    articles_found = result.get("articles_found", 0)
                    articles_processed = result.get("articles_processed", 0)
                    max_expected = test_params["parameters"]["maxResult"]

                    print(f"\n📈 Final Results:")
                    print(f"Max expected articles: {max_expected}")
                    print(f"Articles found: {articles_found}")
                    print(f"Articles processed: {articles_processed}")

                    # Progress calculation verification
                    expected_denominator = (
                        min(articles_found, max_expected)
                        if articles_found > 0
                        else max_expected
                    )
                    expected_final_progress = (
                        (articles_processed / expected_denominator * 100)
                        if expected_denominator > 0
                        else 0
                    )

                    print(f"\n🔍 Progress Calculation Analysis:")
                    print(f"Expected denominator: {expected_denominator}")
                    print(f"Expected final progress: {expected_final_progress:.1f}%")
                    print(f"Actual final progress: {current_progress}%")

                    # Show all updates for detailed analysis
                    print(f"\n📋 All Progress Updates ({len(all_updates)} total):")
                    for i, update in enumerate(all_updates):
                        print(
                            f"  {i+1:2d}. {update['timestamp']} - {update['progress']:3d}% - {update['step']}"
                        )

                    # Check if we got granular updates
                    unique_progress_values = set(
                        update["progress"] for update in all_updates
                    )
                    print(f"\n🎯 Progress Granularity Analysis:")
                    print(f"Unique progress values: {sorted(unique_progress_values)}")

                    if len(unique_progress_values) > 3:
                        print("✅ Good granularity - multiple progress steps detected")
                    else:
                        print(
                            "⚠️  Limited granularity - may need more frequent updates"
                        )

                    return True
                else:
                    error = status_data.get("error", "Unknown error")
                    print(f"❌ Task failed: {error}")
                    return False

            time.sleep(1)  # Check every second for detailed monitoring

    except requests.exceptions.ConnectionError:
        print("❌ Could not connect to API server on port 5001.")
        return False
    except Exception as e:
        print(f"❌ Error during test: {e}")
        return False


if __name__ == "__main__":
    success = test_detailed_progress()
    sys.exit(0 if success else 1)
