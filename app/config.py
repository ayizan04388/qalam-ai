import os

from dotenv import load_dotenv

load_dotenv()


def number(name: str, default: int) -> int:
    return int(os.getenv(name) or default)


ON_RENDER = os.getenv("RENDER") == "true"  # Render khud set karta hai
DATABASE_URL = os.getenv("DATABASE_URL", "")  # khaali ho to laptop wali SQLite file
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# Roz ki hadd, taaki koi poora free quota khatam na kar de.
# Ek script mein Gemini ko 4 se 8 baar poocha jata hai.
DAILY_SCRIPTS = number("DAILY_SCRIPTS", 40)
DAILY_SCRIPTS_PER_VISITOR = number("DAILY_SCRIPTS_PER_VISITOR", 5)
AT_ONCE = number("AT_ONCE", 3)  # ek saath itni script ban sakti hain
KEEP_DAYS = number("KEEP_DAYS", 30)  # iske baad script khud mit jati hai

if not GEMINI_API_KEY:
    raise RuntimeError(".env mein GEMINI_API_KEY nahi mili")
if ON_RENDER and not DATABASE_URL:
    raise RuntimeError("Render par DATABASE_URL zaroori hai, warna data mit jayega")
