"""
MongoDB Connection Manager for OptoLeads

Provides both sync and async connection management with singleton pattern.
"""

import os
from typing import Optional
from pymongo import MongoClient
from pymongo.database import Database
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class MongoConnection:
    """
    Singleton MongoDB connection manager.

    Provides both synchronous and asynchronous database connections.
    Uses environment variables for configuration:
    - MONGO_URI: MongoDB connection string (default: mongodb://localhost:27017/)
    - MONGO_DB_NAME: Database name (default: optobiolabs_leads)
    """

    _sync_client: Optional[MongoClient] = None
    _async_client: Optional[AsyncIOMotorClient] = None

    @classmethod
    def get_sync_client(cls) -> MongoClient:
        """
        Get or create synchronous MongoDB client.

        Returns:
            MongoClient: Pymongo client instance
        """
        if cls._sync_client is None:
            mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
            cls._sync_client = MongoClient(mongo_uri)
        return cls._sync_client

    @classmethod
    def get_sync_db(cls) -> Database:
        """
        Get synchronous database handle.

        Returns:
            Database: Pymongo database instance
        """
        client = cls.get_sync_client()
        db_name = os.getenv("MONGO_DB_NAME", "optobiolabs_leads")
        return client[db_name]

    @classmethod
    def get_async_client(cls) -> AsyncIOMotorClient:
        """
        Get or create asynchronous MongoDB client.

        Returns:
            AsyncIOMotorClient: Motor async client instance
        """
        if cls._async_client is None:
            mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
            cls._async_client = AsyncIOMotorClient(mongo_uri)
        return cls._async_client

    @classmethod
    def get_async_db(cls) -> AsyncIOMotorDatabase:
        """
        Get asynchronous database handle.

        Returns:
            AsyncIOMotorDatabase: Motor async database instance
        """
        client = cls.get_async_client()
        db_name = os.getenv("MONGO_DB_NAME", "optobiolabs_leads")
        return client[db_name]

    @classmethod
    def close_connections(cls):
        """
        Close all open connections.

        Should be called on application shutdown.
        """
        if cls._sync_client:
            cls._sync_client.close()
            cls._sync_client = None
        if cls._async_client:
            cls._async_client.close()
            cls._async_client = None


# Convenience functions for direct access
def get_db() -> Database:
    """
    Get synchronous database handle.

    This is the primary function for accessing MongoDB in tasks and flows.

    Returns:
        Database: Pymongo database instance

    Example:
        >>> from db.connection import get_db
        >>> db = get_db()
        >>> leads_collection = db.leads
    """
    return MongoConnection.get_sync_db()


def get_async_db() -> AsyncIOMotorDatabase:
    """
    Get asynchronous database handle.

    Use this for async tasks and flows.

    Returns:
        AsyncIOMotorDatabase: Motor async database instance

    Example:
        >>> from db.connection import get_async_db
        >>> db = await get_async_db()
        >>> leads_collection = db.leads
    """
    return MongoConnection.get_async_db()


def close_connections():
    """
    Close all database connections.

    Should be called on application shutdown.
    """
    MongoConnection.close_connections()
