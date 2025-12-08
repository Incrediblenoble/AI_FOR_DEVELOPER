# debug_env.py
import os
from dotenv import load_dotenv, find_dotenv

# Print current working directory
print("📁 Current working directory:", os.getcwd())

# Try to find .env
env_path = find_dotenv()
print("📄 .env file found at:", repr(env_path) if env_path else "NOT FOUND")

# Load it
load_dotenv()

# Check the key
key = os.getenv("OPENAI_API_KEY")
print("🔑 OPENAI_API_KEY loaded:", "YES" if key else "NO")
if key:
    print("🔑 Key preview:", key[:8] + "..." if len(key) > 8 else key)
else:
    print("❌ No API key found in environment.")