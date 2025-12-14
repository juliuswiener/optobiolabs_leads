"""
Schema Migration Framework for OptoLeads

Provides a migration system for MongoDB schema changes with up/down support.
Tracks applied migrations in a _migrations collection.
"""

from dataclasses import dataclass
from typing import Callable, List, Optional
from datetime import datetime
from pymongo.database import Database


@dataclass
class Migration:
    """
    Represents a single database migration.

    Attributes:
        id: Unique migration identifier (e.g., "001_add_fit_score_field")
        description: Human-readable description of the migration
        up: Function that applies the migration (takes Database as argument)
        down: Function that reverts the migration (takes Database as argument)
    """

    id: str
    description: str
    up: Callable[[Database], None]
    down: Callable[[Database], None]


class MigrationManager:
    """
    Manages database migrations.

    Tracks applied migrations in the _migrations collection and provides
    methods to apply, revert, and inspect migrations.
    """

    MIGRATIONS_COLLECTION = "_migrations"

    def __init__(self, db: Database):
        """
        Initialize migration manager.

        Args:
            db: MongoDB database instance
        """
        self.db = db
        self.migrations_coll = db[self.MIGRATIONS_COLLECTION]

        # Ensure migrations collection has index
        self.migrations_coll.create_index("migration_id", unique=True)

    def is_applied(self, migration_id: str) -> bool:
        """
        Check if a migration has been applied.

        Args:
            migration_id: Migration identifier

        Returns:
            True if migration is applied, False otherwise
        """
        return self.migrations_coll.find_one({"migration_id": migration_id}) is not None

    def mark_applied(self, migration: Migration):
        """
        Mark a migration as applied.

        Args:
            migration: Migration that was applied
        """
        self.migrations_coll.insert_one(
            {
                "migration_id": migration.id,
                "description": migration.description,
                "applied_at": datetime.utcnow(),
            }
        )

    def mark_reverted(self, migration_id: str):
        """
        Mark a migration as reverted (remove from applied migrations).

        Args:
            migration_id: Migration identifier
        """
        self.migrations_coll.delete_one({"migration_id": migration_id})

    def get_applied_migrations(self) -> List[str]:
        """
        Get list of applied migration IDs.

        Returns:
            List of migration IDs in application order
        """
        docs = self.migrations_coll.find().sort("applied_at", 1)
        return [doc["migration_id"] for doc in docs]

    def migrate(self, migrations: List[Migration], target: Optional[str] = None):
        """
        Apply migrations up to a target migration.

        Args:
            migrations: List of all available migrations in order
            target: Target migration ID (None = apply all)

        Raises:
            ValueError: If target migration not found

        Example:
            >>> from db.connection import get_db
            >>> from db.migrations import MigrationManager, Migration
            >>> db = get_db()
            >>> manager = MigrationManager(db)
            >>> migrations = [
            ...     Migration(
            ...         id="001_add_status_field",
            ...         description="Add status field to leads",
            ...         up=lambda db: db.leads.update_many({}, {"$set": {"status": "pending"}}),
            ...         down=lambda db: db.leads.update_many({}, {"$unset": {"status": ""}}),
            ...     )
            ... ]
            >>> manager.migrate(migrations)
        """
        # Find target index
        if target:
            target_idx = next(
                (i for i, m in enumerate(migrations) if m.id == target), None
            )
            if target_idx is None:
                raise ValueError(f"Migration {target} not found")
            migrations_to_apply = migrations[: target_idx + 1]
        else:
            migrations_to_apply = migrations

        # Apply migrations
        for migration in migrations_to_apply:
            if not self.is_applied(migration.id):
                print(f"Applying migration {migration.id}: {migration.description}")
                try:
                    migration.up(self.db)
                    self.mark_applied(migration)
                    print(f"✓ Migration {migration.id} applied successfully")
                except Exception as e:
                    print(f"✗ Migration {migration.id} failed: {e}")
                    raise
            else:
                print(f"⊘ Migration {migration.id} already applied, skipping")

    def rollback(self, migrations: List[Migration], steps: int = 1):
        """
        Rollback the last N migrations.

        Args:
            migrations: List of all available migrations in order
            steps: Number of migrations to rollback (default: 1)

        Example:
            >>> from db.connection import get_db
            >>> from db.migrations import MigrationManager
            >>> db = get_db()
            >>> manager = MigrationManager(db)
            >>> manager.rollback(migrations, steps=2)  # Rollback last 2 migrations
        """
        applied = self.get_applied_migrations()

        # Get last N applied migrations
        to_rollback = applied[-steps:] if steps < len(applied) else applied

        # Rollback in reverse order
        for migration_id in reversed(to_rollback):
            migration = next((m for m in migrations if m.id == migration_id), None)
            if migration:
                print(f"Rolling back migration {migration.id}: {migration.description}")
                try:
                    migration.down(self.db)
                    self.mark_reverted(migration.id)
                    print(f"✓ Migration {migration.id} rolled back successfully")
                except Exception as e:
                    print(f"✗ Migration {migration.id} rollback failed: {e}")
                    raise
            else:
                print(
                    f"⚠ Migration {migration_id} not found in migration list, skipping"
                )

    def status(self, migrations: List[Migration]):
        """
        Print migration status.

        Args:
            migrations: List of all available migrations

        Example:
            >>> from db.connection import get_db
            >>> from db.migrations import MigrationManager
            >>> db = get_db()
            >>> manager = MigrationManager(db)
            >>> manager.status(migrations)
        """
        applied = set(self.get_applied_migrations())

        print("\nMigration Status:")
        print("-" * 80)

        for migration in migrations:
            status = "✓ Applied" if migration.id in applied else "✗ Pending"
            print(f"{status} | {migration.id} | {migration.description}")

        print("-" * 80)
        print(
            f"Applied: {len(applied)} | Pending: {len(migrations) - len(applied)} | Total: {len(migrations)}"
        )


# Example migrations (to be extended as needed)
MIGRATIONS = [
    Migration(
        id="001_create_indexes",
        description="Create all database indexes",
        up=lambda db: __import__("db.indexes", fromlist=["create_indexes"]).create_indexes(
            db
        ),
        down=lambda db: __import__("db.indexes", fromlist=["drop_indexes"]).drop_indexes(
            db
        ),
    ),
    Migration(
        id="002_add_status_fields",
        description="Add status field to leads collection",
        up=lambda db: db.leads.update_many(
            {"status": {"$exists": False}}, {"$set": {"status": "pending"}}
        ),
        down=lambda db: db.leads.update_many({}, {"$unset": {"status": ""}}),
    ),
    Migration(
        id="003_add_timestamps",
        description="Add created_at and updated_at timestamps to all collections",
        up=lambda db: [
            db[coll].update_many(
                {"created_at": {"$exists": False}},
                {"$set": {"created_at": datetime.utcnow(), "updated_at": datetime.utcnow()}},
            )
            for coll in ["leads", "articles", "organizations"]
        ],
        down=lambda db: [
            db[coll].update_many(
                {}, {"$unset": {"created_at": "", "updated_at": ""}}
            )
            for coll in ["leads", "articles", "organizations"]
        ],
    ),
]


def run_migrations(db: Database, migrations: Optional[List[Migration]] = None):
    """
    Convenience function to run all pending migrations.

    Args:
        db: MongoDB database instance
        migrations: List of migrations (default: MIGRATIONS)

    Example:
        >>> from db.connection import get_db
        >>> from db.migrations import run_migrations
        >>> db = get_db()
        >>> run_migrations(db)
    """
    if migrations is None:
        migrations = MIGRATIONS

    manager = MigrationManager(db)
    manager.migrate(migrations)
