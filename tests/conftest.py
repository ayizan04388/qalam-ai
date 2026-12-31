import os

# Tests kabhi asli database ya Gemini ko nahi chhute
os.environ.update(GEMINI_API_KEY="test-key", DATABASE_URL=os.getenv("TEST_DATABASE_URL", ""))
os.environ.pop("RENDER", None)
