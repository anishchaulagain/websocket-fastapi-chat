from motor.motor_asyncio import AsyncIOMotorClient
from typing import Optional
from src.config import settings
import ssl

class Database:
    client: Optional[AsyncIOMotorClient] = None

database = Database()

async def connect_to_mongo():
    """Create database connection"""
    # Check if it's a MongoDB Atlas connection (mongodb+srv://)
    is_atlas = settings.mongodb_url.startswith("mongodb+srv://")
    
    # Connection options
    connection_options = {
        "serverSelectionTimeoutMS": 10000,  # 10 seconds timeout
    }
    
    # For MongoDB Atlas, we need SSL/TLS
    if is_atlas:
        connection_options["tls"] = True
        connection_options["tlsAllowInvalidCertificates"] = False
        # Ensure the connection string has proper parameters
        mongodb_url = settings.mongodb_url.rstrip('/')
        # Add database name if not present in connection string
        if settings.database_name and settings.database_name not in mongodb_url:
            separator = "?" if "?" in mongodb_url else "/"
            if separator == "?":
                mongodb_url += f"&retryWrites=true&w=majority"
            else:
                mongodb_url += f"/{settings.database_name}?retryWrites=true&w=majority"
        elif "?" in mongodb_url and "retryWrites" not in mongodb_url:
            mongodb_url += "&retryWrites=true&w=majority"
        elif "?" not in mongodb_url:
            mongodb_url += "?retryWrites=true&w=majority"
    else:
        mongodb_url = settings.mongodb_url
    
    try:
        database.client = AsyncIOMotorClient(mongodb_url, **connection_options)
        # Test the connection
        await database.client.admin.command('ping')
        print(f"✓ Connected to MongoDB successfully")
    except Exception as e:
        print(f"✗ Failed to connect to MongoDB: {e}")
        print(f"  Connection string: {mongodb_url[:50]}...")  # Don't print full URL with credentials
        raise

async def close_mongo_connection():
    """Close database connection"""
    if database.client:
        database.client.close()
        print("Disconnected from MongoDB")

def get_database():
    """Get database instance"""
    return database.client[settings.database_name]

