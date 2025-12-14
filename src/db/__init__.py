"""Database layer for OptoLeads."""

from db.connection import get_db, get_async_db, close_connections
from db.indexes import create_indexes, drop_indexes, list_indexes, INDEXES
from db.migrations import (
    Migration,
    MigrationManager,
    run_migrations,
    MIGRATIONS,
)

__all__ = [
    # Connection
    "get_db",
    "get_async_db",
    "close_connections",
    # Indexes
    "create_indexes",
    "drop_indexes",
    "list_indexes",
    "INDEXES",
    # Migrations
    "Migration",
    "MigrationManager",
    "run_migrations",
    "MIGRATIONS",
]
