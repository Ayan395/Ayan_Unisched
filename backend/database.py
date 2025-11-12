from pymongo import MongoClient
from typing import Optional

# --- Global Variables ---
# CRITICAL FIX: These must be defined here so they exist globally 
# when other files (like auth.py) import them.
client: Optional[MongoClient] = None
db = None

# NOTE: Replace this with your actual connection string
CONNECTION_STRING = "mongodb+srv://ayansalman395_db_user:nxcs3v5y0MLIMXLj@cluster0.apvsxyu.mongodb.net/?appName=Cluster0"


def connect_to_mongo():
    """Connects to MongoDB and initializes the GLOBAL 'client' and 'db' variables."""
    global client, db  # <-- CRITICAL: Declares intent to modify the global variables
    
    if client:
        return # Already connected
        
    try:
        # Create the client
        client = MongoClient(CONNECTION_STRING) 
        
        # Test the connection (optional but good practice)
        client.admin.command('ping')
        
        # Get the database instance - CRITICAL: Must assign to global db
        db = client['unisched_db']
        print(f"MongoDB connected successfully. Database: {db.name}")
        
    except Exception as e:
        print(f"An error occurred connecting to MongoDB: {e}")
        client = None
        db = None
        raise  # Re-raise to ensure we know if connection fails


def close_mongo_connection():
    """Closes the GLOBAL MongoDB connection."""
    global client, db
    
    if client:
        client.close()
        client = None
        db = None

# This part lets you still test the file by running `python backend/database.py`
if __name__ == "__main__":
    connect_to_mongo()
    if db:
        print("Database object created successfully.")
        close_mongo_connection()
    else:
        print("Failed to create database object.")