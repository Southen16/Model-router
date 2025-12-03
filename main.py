# main.py
# ------------------------------------------------------
# FastAPI + MongoDB (Atlas) — Single file application
# Clean, readable, production-ready starter
# ------------------------------------------------------

from fastapi import FastAPI
from pymongo import MongoClient
from pydantic import BaseModel
import urllib.parse


# ------------------------------------------------------
# 1. FastAPI App
# ------------------------------------------------------
app = FastAPI(title="Model Router API", version="1.0")


# ------------------------------------------------------
# 2. MongoDB Connection
# ------------------------------------------------------
username = "southenn314_db_user"
password = urllib.parse.quote_plus("<your_password_here>")  # escape special chars
cluster_url = "cluster0.chv5req.mongodb.net"
app_name = "Cluster0"

MONGO_URI = (
    f"mongodb+srv://{username}:{password}@{cluster_url}/"
    f"?retryWrites=true&w=majority&appName={app_name}"
)

try:
    client = MongoClient(MONGO_URI)
    db = client["model_router_db"]
    users_collection = db["users"]
    print("✅ Connected to MongoDB Atlas successfully!")

except Exception as e:
    print("❌ MongoDB Connection Error:", e)
    raise e


# ------------------------------------------------------
# 3. Pydantic Model
# ------------------------------------------------------
class User(BaseModel):
    name: str
    email: str


# ------------------------------------------------------
# 4. API Routes
# ------------------------------------------------------

@app.get("/")
def home():
    return {"message": "API is running successfully!"}


@app.post("/users")
def create_user(user: User):
    """Insert a new user into the DB."""
    inserted_id = users_collection.insert_one(user.dict()).inserted_id
    return {"message": "User created", "id": str(inserted_id)}


@app.get("/users")
def get_users():
    """Fetch all users."""
    data = []
    for user in users_collection.find():
        user["_id"] = str(user["_id"])  # convert ObjectId to string
        data.append(user)
    return data


@app.put("/users/{name}")
def update_user(name: str, user: User):
    """Update user by name."""
    result = users_collection.update_one(
        {"name": name},
        {"$set": user.dict()}
    )
    return {"updated_count": result.modified_count}


@app.delete("/users/{name}")
def delete_user(name: str):
    """Delete a user by name."""
    result = users_collection.delete_one({"name": name})
    return {"deleted_count": result.deleted_count}


# ------------------------------------------------------
# 5. Run with:
# uvicorn main:app --reload
# ------------------------------------------------------