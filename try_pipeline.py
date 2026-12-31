"""Terminal mein pipeline chala kar dekhne ke liye:

python try_pipeline.py "ghar par chai ka business"
"""

import os
import sys

from dotenv import load_dotenv
from google import genai
from pydantic import ValidationError

from app.pipeline import PipelineError, Request, run


def main():
    load_dotenv()
    if not os.getenv("GEMINI_API_KEY"):
        sys.exit(".env mein GEMINI_API_KEY nahi mili")
    try:
        req = Request(topic=" ".join(sys.argv[1:]))
    except ValidationError:
        sys.exit('Topic likhiye (3 se 200 akshar): python try_pipeline.py "chai ka business"')

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    try:
        for name, result in run(client, req):
            print(f"\n===== {name.upper()} =====")
            print(result.model_dump_json(indent=2))
    except PipelineError as e:
        sys.exit(f"Ruk gaya: {e}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
