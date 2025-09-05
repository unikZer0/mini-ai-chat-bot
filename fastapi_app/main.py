from fastapi import FastAPI, Request, Depends
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session
from sqlalchemy import text
import requests
import re

from .database import engine, get_session, create_db_and_tables
from .models import Product

create_db_and_tables()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500", "http://localhost:5500"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

OLLAMA_URL = "http://localhost:11434/api/generate"

@app.post("/chat")
async def chat(request: Request, session: Session = Depends(get_session)):
    body = await request.json()
    user_message = body.get("message")

    try:
        prompt = f"""
        You are an assistant that converts natural language into SQL for a PostgreSQL database.
        The table is `products` with columns: id (int), name (text), category (text), stock (int).

        Rules:
        - Always use correct column names exactly as given.
        - Use ILIKE with %...% for fuzzy matching text (case-insensitive).
        - If user asks "how many", return SUM(stock).
        - Do not return explanation, only SQL query without ``` formatting.

        User question: "{user_message}"
        """

        response = requests.post(
            OLLAMA_URL,
            json={"model": "gemma:7b", "prompt": prompt, "stream": False}
        )

        data = response.json()
        raw_sql = data.get("response", "").strip()

        sql_query = re.sub(r"^```sql|^```|```$", "", raw_sql, flags=re.MULTILINE).strip()

        try:
            result = session.exec(text(sql_query)).all()

            keyword = (
                user_message.lower()
                .replace("how many", "")
                .replace("in stock", "")
                .strip()
            )

            if result:
                (stock_count,) = result[0]
                answer = f"There are {stock_count} {keyword}(s) in stock."

            else:
                answer = str(result)

        except Exception as e:
            answer = f"Error running query: {str(e)}"

        return JSONResponse({"answer": answer, "sql": sql_query})

    except Exception as e:
        return JSONResponse({
            "answer": f"Ollama service not available. Error: {str(e)}",
            "sql": "N/A"
        })

