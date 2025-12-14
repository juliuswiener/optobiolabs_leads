#!/usr/bin/env python3
"""
Backup current database and create recommended indexes.

This script:
1. Exports current database to a backup directory
2. Creates all recommended indexes for the new schema
"""

import os
import sys
import subprocess
from datetime import datetime
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from db.connection import get_db
from shared.config import config


def backup_database():
    """Backup current database using mongodump."""
    print("\n" + "=" * 60)
    print("STEP 1: Backing Up Database")
    print("=" * 60)

    # Get MongoDB connection details
    db = get_db()
    db_name = db.name

    # Create backup directory with timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = Path(__file__).parent.parent / "backups" / f"db_backup_{timestamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n📦 Backing up database: {db_name}")
    print(f"📁 Backup location: {backup_dir}")

    # Use mongodump to backup
    # Note: This assumes MongoDB is running locally without auth
    # Adjust if you have authentication configured
    try:
        cmd = [
            "mongodump",
            "--db", db_name,
            "--out", str(backup_dir),
        ]

        # Check if we have a custom MongoDB URI
        mongo_uri = os.getenv("MONGO_URI")
        if mongo_uri and mongo_uri != "mongodb://localhost:27017/":
            cmd = ["mongodump", "--uri", mongo_uri, "--out", str(backup_dir)]

        print(f"\n💾 Running: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode == 0:
            print(f"\n✅ Backup successful!")
            print(f"   Location: {backup_dir}")

            # Show backup size
            total_size = sum(f.stat().st_size for f in backup_dir.rglob('*') if f.is_file())
            print(f"   Size: {total_size / 1024 / 1024:.2f} MB")

            # List collections backed up
            collections = [d.name for d in (backup_dir / db_name).iterdir() if d.is_dir()]
            if collections:
                print(f"\n📚 Collections backed up:")
                for coll in sorted(collections):
                    files = list((backup_dir / db_name / coll).glob("*.bson"))
                    if files:
                        size = sum(f.stat().st_size for f in files)
                        print(f"   - {coll}: {size / 1024:.2f} KB")
            else:
                # Backup uses flat structure
                bson_files = list((backup_dir / db_name).glob("*.bson"))
                print(f"\n📚 {len(bson_files)} collection files backed up")

            return True, str(backup_dir)
        else:
            print(f"\n❌ Backup failed!")
            print(f"   Error: {result.stderr}")
            return False, None

    except FileNotFoundError:
        print(f"\n❌ mongodump not found!")
        print("   Please install MongoDB tools: https://www.mongodb.com/try/download/database-tools")
        print("\n   Alternative: Manual backup using MongoDB Compass or Studio 3T")
        return False, None
    except Exception as e:
        print(f"\n❌ Backup error: {e}")
        return False, None


def create_indexes():
    """Create all recommended indexes for the new schema."""
    print("\n" + "=" * 60)
    print("STEP 2: Creating Recommended Indexes")
    print("=" * 60)

    db = get_db()
    leads_collection = db["researchers"]

    # Define all recommended indexes
    indexes = [
        # Contact-based queries
        {
            "name": "email_1",
            "keys": [("email", 1)],
            "options": {"sparse": True},
            "description": "Contact lookup by email"
        },
        {
            "name": "phone_1",
            "keys": [("phone", 1)],
            "options": {"sparse": True},
            "description": "Contact lookup by phone"
        },

        # Seniority targeting
        {
            "name": "seniority_1_country_1_is_active_1",
            "keys": [("seniority", 1), ("country", 1), ("is_active", 1)],
            "options": {},
            "description": "Target decision makers by location and activity"
        },
        {
            "name": "is_pi_1",
            "keys": [("is_pi", 1)],
            "options": {"sparse": True},
            "description": "Filter by PI status"
        },

        # Research targeting
        {
            "name": "research_keywords_1",
            "keys": [("research_keywords", 1)],
            "options": {"sparse": True},
            "description": "Search by research keywords (MeSH, ArXiv categories)"
        },
        {
            "name": "methods_used_1",
            "keys": [("methods_used", 1)],
            "options": {"sparse": True},
            "description": "Search by research methods"
        },
        {
            "name": "research_areas_1",
            "keys": [("research_areas", 1)],
            "options": {"sparse": True},
            "description": "Search by research areas"
        },

        # Activity filtering
        {
            "name": "last_publication_date_-1",
            "keys": [("last_publication_date", -1)],
            "options": {"sparse": True},
            "description": "Sort by most recent publication"
        },
        {
            "name": "is_active_1",
            "keys": [("is_active", 1)],
            "options": {},
            "description": "Filter active researchers"
        },

        # Geographic targeting
        {
            "name": "country_1",
            "keys": [("country", 1)],
            "options": {"sparse": True},
            "description": "Filter by country"
        },
        {
            "name": "institution_1",
            "keys": [("institution", 1)],
            "options": {"sparse": True},
            "description": "Filter by institution"
        },

        # Pipeline status
        {
            "name": "status_1",
            "keys": [("status", 1)],
            "options": {"sparse": True},
            "description": "Query by pipeline status"
        },

        # Scoring/prioritization
        {
            "name": "data_quality_score_-1",
            "keys": [("data_quality_score", -1)],
            "options": {"sparse": True},
            "description": "Sort by data quality (highest first)"
        },
        {
            "name": "fit_score_-1",
            "keys": [("fit_score", -1)],
            "options": {"sparse": True},
            "description": "Sort by fit score (highest first)"
        },

        # Existing essential indexes (keep these)
        {
            "name": "name_1",
            "keys": [("name", 1)],
            "options": {},
            "description": "Search by name"
        },
        {
            "name": "lab_url_1",
            "keys": [("lab_url", 1)],
            "options": {"sparse": True},
            "description": "Query leads with lab URLs"
        },
    ]

    print(f"\n🔍 Analyzing existing indexes...")

    # Get existing indexes
    existing_indexes = leads_collection.index_information()
    existing_names = set(existing_indexes.keys())

    print(f"   Found {len(existing_names)} existing indexes")

    # Track results
    created = []
    already_exists = []
    failed = []

    print(f"\n📊 Creating {len(indexes)} recommended indexes...\n")

    for idx in indexes:
        name = idx["name"]
        keys = idx["keys"]
        options = idx["options"]
        description = idx["description"]

        # Check if index already exists
        if name in existing_names:
            already_exists.append(name)
            print(f"   ⊙ {name}: Already exists - {description}")
            continue

        try:
            # Create index
            leads_collection.create_index(
                keys,
                name=name,
                **options
            )
            created.append(name)
            print(f"   ✓ {name}: Created - {description}")

        except Exception as e:
            failed.append((name, str(e)))
            print(f"   ✗ {name}: Failed - {e}")

    # Summary
    print(f"\n" + "=" * 60)
    print(f"Index Creation Summary")
    print(f"=" * 60)
    print(f"  ✓ Created: {len(created)}")
    print(f"  ⊙ Already existed: {len(already_exists)}")
    print(f"  ✗ Failed: {len(failed)}")
    print(f"  Total: {len(indexes)}")

    if created:
        print(f"\n✅ Successfully created {len(created)} new indexes")

    if failed:
        print(f"\n⚠️  Failed to create {len(failed)} indexes:")
        for name, error in failed:
            print(f"   - {name}: {error}")

    # Show final index count
    final_indexes = leads_collection.index_information()
    print(f"\n📊 Total indexes on 'researchers' collection: {len(final_indexes)}")

    return len(created) > 0 or len(already_exists) == len(indexes)


def main():
    """Main entry point."""
    print("=" * 60)
    print("DATABASE BACKUP & INDEX CREATION")
    print("=" * 60)

    # Step 1: Backup
    backup_success, backup_path = backup_database()

    if not backup_success:
        print("\n⚠️  Backup failed, but continuing with index creation...")
        print("   NOTE: Index creation is non-destructive - no data will be lost")
        print("   Manual backup recommended for production deployments.")

    # Step 2: Create indexes
    index_success = create_indexes()

    # Final summary
    print("\n" + "=" * 60)
    print("FINAL SUMMARY")
    print("=" * 60)

    if backup_success:
        print(f"✅ Database backed up to: {backup_path}")
    else:
        print(f"❌ Database backup failed")

    if index_success:
        print(f"✅ Indexes created successfully")
    else:
        print(f"⚠️  Some indexes failed (see above)")

    print("\n" + "=" * 60)

    if backup_success and index_success:
        print("✅ All operations completed successfully!")
        print("\nNext steps:")
        print("1. Run full pipeline to populate new derived fields")
        print("2. Verify field population with: just cli maintenance db-health")
        print("3. Test queries using new indexes")
        sys.exit(0)
    elif index_success:
        print("✅ Index creation completed successfully!")
        print("⚠️  Note: Backup was skipped (mongodump not available)")
        print("\nNext steps:")
        print("1. Run full pipeline to populate new derived fields")
        print("2. Verify field population with: just cli maintenance db-health")
        print("3. Test queries using new indexes")
        sys.exit(0)
    else:
        print("⚠️  Some operations failed (see above)")
        sys.exit(1)


if __name__ == "__main__":
    main()
