#!/usr/bin/env python3
"""
Create database indexes for the relationships collection.

This script creates all necessary indexes for optimal query performance
on the relationships collection.
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from db.connection import get_db
from db.indexes import create_indexes

def main():
    print("Creating database indexes for relationships collection...")
    print("-" * 60)

    try:
        db = get_db()
        result = create_indexes(db)

        if "relationships" in result:
            indexes = result["relationships"]
            print(f"\n✅ Successfully created {len(indexes)} indexes for 'relationships' collection:")
            for idx in indexes:
                print(f"   - {idx}")
        else:
            print("\n⚠️  No indexes created for 'relationships' collection")
            print("    This might mean the collection doesn't exist yet or indexes already exist.")

        print("\n" + "-" * 60)
        print("Index creation complete!")

        # Show all collections with their index counts
        print("\nAll collections:")
        for coll_name, indexes in result.items():
            print(f"  {coll_name}: {len(indexes)} indexes")

    except Exception as e:
        print(f"\n❌ Error creating indexes: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
