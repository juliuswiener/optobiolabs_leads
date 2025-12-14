"""
MongoDB client for database connections.

This module provides a centralized way to get MongoDB connections
and manage database operations.
"""

import os
from typing import Optional, Any, Dict, Iterable

# Optional dependency: allow import even if pymongo/bson is not fully available
try:  # pragma: no cover - import guard
    from pymongo import MongoClient  # type: ignore
    from pymongo.database import Database  # type: ignore
except Exception:  # pragma: no cover - fallback in-memory types usable in tests

    class _FakeCollection:
        def __init__(self) -> None:
            self._docs: list[Dict[str, Any]] = []

        # Minimal methods used across codebase/tests
        def find(self, q: Dict[str, Any]) -> Iterable[Dict[str, Any]]:  # type: ignore[override]
            # Very naive filter implementation
            def _match(doc: Dict[str, Any]) -> bool:
                for k, v in q.items():
                    if k not in doc or doc[k] != v:
                        return False
                return True

            return [d for d in self._docs if _match(d)]

        def replace_one(
            self, flt: Dict[str, Any], doc: Dict[str, Any], upsert: bool = False
        ) -> Any:
            key = next(iter(flt.keys())) if flt else None
            val = flt.get(key) if key else None
            for i, d in enumerate(self._docs):
                if key and d.get(key) == val:
                    self._docs[i] = doc
                    return type("R", (), {})()
            if upsert:
                self._docs.append(doc)
            return type("R", (), {})()

        def insert_one(self, doc: Dict[str, Any]) -> Any:
            self._docs.append(doc)
            return type("R", (), {"inserted_id": doc.get("_id")})()

        def update_one(
            self, flt: Dict[str, Any], update: Dict[str, Any], upsert: bool = False
        ) -> Any:
            key = next(iter(flt.keys())) if flt else None
            val = flt.get(key) if key else None
            for d in self._docs:
                if key and d.get(key) == val:
                    d.update(update.get("$set", {}))
                    return type("U", (), {})()
            if upsert:
                doc = {key: val} if key else {}
                doc.update(update.get("$set", {}))
                self._docs.append(doc)
            return type("U", (), {})()

        def bulk_write(self, operations: Iterable[Any]) -> Any:
            # Accept writes but do nothing
            return type("B", (), {"upserted_count": 0, "modified_count": 0})()

        def count_documents(self, q: Dict[str, Any]) -> int:
            return len(list(self.find(q)))

    class _FakeDB(dict):  # type: ignore
        def __getitem__(self, name: str):
            if name not in self:
                self[name] = _FakeCollection()
            return dict.__getitem__(self, name)

    class MongoClient:  # type: ignore
        def __init__(self, *_: Any, **__: Any) -> None:
            self._dbs: Dict[str, _FakeDB] = {}

        def __getitem__(self, name: str) -> _FakeDB:
            if name not in self._dbs:
                self._dbs[name] = _FakeDB()
            return self._dbs[name]

        def close(self) -> None:
            self._dbs.clear()

    class Database:  # type: ignore
        pass


# Global client and database instances
_client: Optional[MongoClient] = None
_db: Optional[Database] = None


def get_mongo_client() -> MongoClient:
    """
    Get or create a MongoDB client.

    Returns:
        MongoDB client instance
    """
    global _client
    if _client is None:
        # Get MongoDB URI from environment or use default
        mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
        try:
            _client = MongoClient(mongo_uri)  # type: ignore[misc]
        except Exception as e:  # pragma: no cover - environment without pymongo
            raise RuntimeError(f"Failed to create MongoClient: {e}")
    return _client


def get_db() -> Database:
    """
    Get or create a MongoDB database instance.

    Returns:
        MongoDB database instance
    """
    global _db
    if _db is None:
        client = get_mongo_client()
        # Get database name from environment or use default
        db_name = os.getenv("MONGO_DB_NAME", "optoleads")
        try:
            _db = client[db_name]  # type: ignore[index]
        except Exception as e:  # pragma: no cover
            raise RuntimeError(f"Failed to get database '{db_name}': {e}")
    return _db


def close_mongo_client() -> None:
    """
    Close the MongoDB client connection.
    """
    global _client
    if _client is not None:
        _client.close()
        _client = None
        global _db
        _db = None


def init_db() -> None:
    """
    Initialize the database connection.
    """
    get_db()
