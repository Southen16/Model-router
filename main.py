# main.py
# ------------------------------------------------------
# Smart Model Router — Cost-Saver (MongoDB Atlas + FastAPI)
# Routes prompts: Simple → Llama 3 70B (Groq, cheap), Complex → GPT-4o (smart)
# Logs costs/savings to MongoDB. Bonus: User CRUD from your original.
# ------------------------------------------------------

from fastapi import FastAPI
from pydantic import BaseModel
from datetime import datetime
from openai import AsyncOpenAI
from motor.motor_asyncio import AsyncIOMotorClient  # pip install motor
import os
import urllib.parse
from dotenv import load_dotenv
load_dotenv()

# ------------------------------------------------------
# 1. FastAPI App
# ------------------------------------------------------
app = FastAPI(title="Smart Model Router — MongoDB Edition", version="1.0")

# ------------------------------------------------------
# 2. MongoDB Setup (Async Motor for production speed)
# ------------------------------------------------------
username = "southenn314_db_user"
password = urllib.parse.quote_plus(os.getenv("MONGO_PASSWORD", "<your_password_here>"))  # Use env var!
cluster_url = "cluster0.chv5req.mongodb.net"
app_name = "Cluster0"

MONGO_URI = (
    f"mongodb+srv://{username}:{password}@{cluster_url}/"
    f"?retryWrites=true&w=majority&appName={app_name}"
)

mongo_client = AsyncIOMotorClient(MONGO_URI)
db = mongo_client["model_router_db"]
logs_collection = db["logs"]  # For router logs
users_collection = db["users"]  # Your original users table

@app.on_event("startup")
async def startup_event():
    # Test connection
    try:
        await mongo_client.admin.command('ping')
        print("✅ Connected to MongoDB Atlas!")
    except Exception as e:
        print("❌ MongoDB Connection Error:", e)
        raise e

# ------------------------------------------------------
# 3. LLM Clients (Groq + OpenAI)
# ------------------------------------------------------
groq_client = AsyncOpenAI(
    api_key=os.getenv("GROQ_API_KEY"),
    base_url="https://api.groq.com/openai/v1"
)
openai_client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# ------------------------------------------------------
# 4. Pricing (Dec 2025 rates — $/per token)
# ------------------------------------------------------
PRICING = {
    "llama-3.3-70b-versatile": {"input": 0.00000059, "output": 0.00000079},  # Groq ~free (Llama 3.3 70B)
    "gpt-4o": {"input": 0.000005, "output": 0.000015}                # OpenAI pricey
}

# ------------------------------------------------------
# 5. Classifier Prompt (Zero-shot magic)
# ------------------------------------------------------
CLASSIFIER_SYSTEM_PROMPT = """
You are an expert routing classifier.
Classify the user prompt into SIMPLE or COMPLEX.
SIMPLE → greetings, chit-chat, facts, short summaries, translations.
COMPLEX → coding, math, reasoning, long explanations.
Reply ONLY: SIMPLE or COMPLEX.
"""

# ------------------------------------------------------
# 6. Pydantic Models
# ------------------------------------------------------
class ChatRequest(BaseModel):
    prompt: str

class User(BaseModel):
    name: str
    email: str

# ------------------------------------------------------
# 7. Core Router Endpoint (/chat — The Magic)
# ------------------------------------------------------
@app.post("/chat")
async def chat(request: ChatRequest):
    # Step 1: Classify difficulty (cheap Groq call)
    classifier_resp = await groq_client.chat.completions.create(
        model="llama-3.3-70b-versatile",  # <-- FIXED: New model ID
        messages=[
            {"role": "system", "content": CLASSIFIER_SYSTEM_PROMPT},
            {"role": "user", "content": request.prompt}
        ],
        temperature=0,
        max_tokens=5
    )
    difficulty = classifier_resp.choices[0].message.content.strip().upper()

    # Step 2: Route to model
    if difficulty == "SIMPLE":
        model = "llama-3.3-70b-versatile"  # <-- FIXED: Use new ID here too
        client = groq_client
    else:
        model = "gpt-4o"
        client = openai_client

    # Step 3: Generate response
    resp = await client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": request.prompt}],
        temperature=0.7,
        max_tokens=1024
    )
    usage = resp.usage
    prompt_tokens = usage.prompt_tokens
    completion_tokens = usage.completion_tokens

    # Step 4: Calculate costs & savings
    actual_cost = (
        prompt_tokens * PRICING[model]["input"] +
        completion_tokens * PRICING[model]["output"]
    )
    cost_if_gpt4o = (
        prompt_tokens * PRICING["gpt-4o"]["input"] +
        completion_tokens * PRICING["gpt-4o"]["output"]
    )
    saved_usd = cost_if_gpt4o - actual_cost

    # Step 5: Log to MongoDB
    log_doc = {
        "timestamp": datetime.utcnow(),
        "prompt": request.prompt[:200],  # Truncate for storage
        "difficulty": difficulty,
        "model_used": model,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "cost_usd": actual_cost,
        "cost_if_gpt4o": cost_if_gpt4o,
        "saved_usd": saved_usd
    }
    await logs_collection.insert_one(log_doc)

    # Step 6: Total savings (quick aggregation)
    total_saved_cursor = await logs_collection.aggregate([{"$group": {"_id": None, "total": {"$sum": "$saved_usd"}}}]).to_list(length=1)
    total_saved = total_saved_cursor[0]["total"] if total_saved_cursor else 0.0

    # Response
    return {
        "reply": resp.choices[0].message.content,
        "difficulty": difficulty,
        "model_used": "Llama 3 70B (Groq)" if difficulty == "SIMPLE" else "GPT-4o",
        "cost_this_request": f"${actual_cost:.6f}",
        "would_have_cost_gpt4o": f"${cost_if_gpt4o:.6f}",
        "you_saved_this": f"${saved_usd:.6f}",
        "total_saved_all_time": f"${total_saved:.4f}"
    }

# ------------------------------------------------------
# 8. Stats Endpoint (Router Insights)
# ------------------------------------------------------
@app.get("/stats")
async def stats():
    total_requests = await logs_collection.count_documents({})
    groq_count = await logs_collection.count_documents({"model_used": "llama3-70b-8192"})
    gpt4o_count = await logs_collection.count_documents({"model_used": "gpt-4o"})
    
    total_saved_cursor = await logs_collection.aggregate([{"$group": {"_id": None, "total": {"$sum": "$saved_usd"}}}]).to_list(length=1)
    total_saved = total_saved_cursor[0]["total"] if total_saved_cursor else 0.0
    
    return {
        "total_requests": total_requests,
        "total_saved_usd": f"${total_saved:.4f}",
        "groq_requests": groq_count,
        "gpt4o_requests": gpt4o_count,
        "savings_rate": f"{(groq_count / total_requests * 100):.1f}%" if total_requests > 0 else "0%"
    }

# ------------------------------------------------------
# 9. Your Original User CRUD (Bonus — Keep It!)
# ------------------------------------------------------
@app.get("/")
async def home():
    return {"message": "Smart Model Router API is running! Try /chat or /users."}

@app.post("/users")
async def create_user(user: User):
    await users_collection.insert_one(user.dict())
    return {"message": "User created successfully!"}

@app.get("/users")
async def get_users():
    users = []
    async for user in users_collection.find():
        user["_id"] = str(user["_id"])
        users.append(user)
    return users

@app.put("/users/{name}")
async def update_user(name: str, user: User):
    result = await users_collection.update_one(
        {"name": name},
        {"$set": user.dict()}
    )
    return {"modified_count": result.modified_count}

@app.delete("/users/{name}")
async def delete_user(name: str):
    result = await users_collection.delete_one({"name": name})
    return {"deleted_count": result.deleted_count}

# ------------------------------------------------------
# Run: uvicorn main:app --reload
# ------------------------------------------------------
