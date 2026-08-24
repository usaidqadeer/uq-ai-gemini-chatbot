import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator
from uuid import uuid4

import firebase_admin
from firebase_admin import auth as firebase_auth, credentials
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from dotenv import load_dotenv


load_dotenv()


# --------------------------------------------------
# Application
# --------------------------------------------------

app = FastAPI(
    title="UQ AI Online API",
    description=(
        "Online AI with Gemini, Firebase Authentication, "
        "streaming and SQLite history"
    ),
    version="6.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://uq-ai-chatbot.web.app",
        "https://uq-ai-chatbot.firebaseapp.com",
        "https://uq-ai-gemini-chatbot.netlify.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------
# Settings
# --------------------------------------------------

DEFAULT_MODEL = "gemini-3.5-flash-lite"

ALLOWED_MODELS = {
    "gemini-3.5-flash-lite": {
        "name": "Gemini 3.5 Flash-Lite",
        "description": (
            "Fast online model - daily questions "
            "aur low latency ke liye"
        ),
        "speed": "Fast",
    },
    "gemini-3.5-flash": {
        "name": "Gemini 3.5 Flash",
        "description": (
            "Smart online model - detail aur "
            "reasoning ke liye"
        ),
        "speed": "Balanced",
    },
}

MAX_MESSAGE_LENGTH = 4000
MAX_MEMORY_MESSAGES = 20
MAX_HISTORY_MESSAGES = 100

BASE_DIRECTORY = Path(__file__).resolve().parent
# Vercel serverless functions can only write temporary files inside /tmp.
# Local development continues to use chat_history.db in the project folder.
DATABASE_PATH = (
    Path("/tmp/chat_history.db")
    if os.getenv("VERCEL")
    else BASE_DIRECTORY / "chat_history.db"
)
FIREBASE_KEY_PATH = BASE_DIRECTORY / "firebase-service-account.json"
FIREBASE_SERVICE_ACCOUNT_JSON = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON", "")

if not firebase_admin._apps:
    if FIREBASE_SERVICE_ACCOUNT_JSON:
        firebase_credential = credentials.Certificate(
            json.loads(FIREBASE_SERVICE_ACCOUNT_JSON)
        )
    elif FIREBASE_KEY_PATH.exists():
        firebase_credential = credentials.Certificate(FIREBASE_KEY_PATH)
    else:
        raise RuntimeError(
            "Firebase credentials configure nahi hain."
        )
    firebase_admin.initialize_app(firebase_credential)


def get_gemini_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "YOUR_GEMINI_KEY":
        raise RuntimeError("GEMINI_API_KEY configure nahi hai.")
    return genai.Client(api_key=api_key)


def get_current_user(authorization: str = Header(default="")) -> dict:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Login required.")

    token = authorization[7:].strip()
    try:
        decoded = firebase_auth.verify_id_token(token)
    except Exception as error:
        print(
            "Firebase token verification failed:",
            type(error).__name__,
            str(error),
        )
        raise HTTPException(
            status_code=401,
            detail=f"Invalid login token: {type(error).__name__}",
        ) from error

    return decoded


def user_session_id(user_id: str, session_id: str) -> str:
    safe_id = clean_session_id(session_id)
    prefix = f"{user_id}__"
    return safe_id if safe_id.startswith(prefix) else f"{prefix}{safe_id}"


SYSTEM_PROMPT = """
You are UQ AI Assistant, a helpful local text AI assistant.

Rules:

1. User duniya ki jis bhi language mein jawab maange, poora jawab usi language
   mein do. Urdu, English, Arabic, Punjabi, Hindi, French, Spanish aur dusri
   tamam languages support karo.
2. Agar user koi language explicitly maange to us request ko current sawal ki
   language par priority do.
3. Agar user language explicitly na maange to current user message ki language
   mein jawab do.
4. Agar user Urdu maange to Urdu Ø±Ø³Ù… Ø§Ù„Ø®Ø· Ø§Ø³ØªØ¹Ù…Ø§Ù„ Ú©Ø±ÙˆØŒ Roman Urdu Ù†ÛÛŒÚºÛ”
5. Roman Urdu maange to simple Roman Urdu mein jawab do.
6. Hindi ya Devanagari script use na karo.
7. Programming code proper Markdown code blocks mein do.
8. Jawab accurate, helpful aur asaan rakho.
9. User ke sawal ko carefully samjho.
10. Agar information confirm na ho to clearly batao.
11. Previous conversation ko yaad rakh kar jawab do.
12. User ki private information expose na karo.
13. Sirf text-based sawalon ka jawab do.
"""


def language_instruction(message: str) -> str:
    text = message.strip()
    lowered = text.lower()

    if any(
        phrase in lowered
        for phrase in (
            "roman urdu",
            "roman-urdu",
            "romanurdu",
        )
    ):
        return (
            "ABSOLUTE LANGUAGE RULE: Reply ONLY in simple Roman Urdu using "
            "English/Latin letters (A-Z). Do not use Urdu, Arabic, Hindi, "
            "Bengali or any other script. Example style: 'Main theek hoon. "
            "Aap kaise hain?' Never mix scripts."
        )

    urdu_characters = any(
        "\u0600" <= character <= "\u06ff"
        for character in text
    )

    if urdu_characters or any(
        phrase in lowered
        for phrase in (
            "urdu mein",
            "urdu me",
            "urdu mn",
            "answer in urdu",
            "reply in urdu",
        )
    ):
        return (
            "ABSOLUTE LANGUAGE RULE: Ø¬ÙˆØ§Ø¨ ØµØ±Ù ØµØ§Ù Ø§Ø±Ø¯Ùˆ Ø±Ø³Ù… Ø§Ù„Ø®Ø· Ù…ÛŒÚº Ø¯ÛŒÚºÛ” "
            "Roman UrduØŒ Hindi ÛŒØ§ Ú©Ø³ÛŒ Ø¯ÙˆØ³Ø±ÛŒ Ø²Ø¨Ø§Ù† Ú©Ø§ Ø±Ø³Ù… Ø§Ù„Ø®Ø· Ø§Ø³ØªØ¹Ù…Ø§Ù„ Ù†Û Ú©Ø±ÛŒÚºÛ”"
        )

    if any(
        phrase in lowered
        for phrase in (
            "in english",
            "english mein",
            "english me",
            "english mn",
            "answer in english",
        )
    ):
        return (
            "ABSOLUTE LANGUAGE RULE: Answer only in clear English. "
            "Do not mix scripts or languages."
        )

    return (
        "IMPORTANT MULTILINGUAL RULE FOR THIS RESPONSE: Detect whether the "
        "user explicitly requested a response language. If yes, answer entirely "
        "in that requested language. Otherwise answer in the language of the "
        "current user message. Support every language you understand. If Urdu "
        "is requested, use Urdu script; if Roman Urdu is requested, use Roman "
        "Urdu. Keep programming code and unavoidable technical names unchanged."
    )


# --------------------------------------------------
# Request models
# --------------------------------------------------

class ChatRequest(BaseModel):
    message: str = Field(
        min_length=1,
        max_length=MAX_MESSAGE_LENGTH,
    )

    session_id: str = Field(
        default="default",
        min_length=1,
        max_length=100,
    )

    model_name: str = Field(
        default=DEFAULT_MODEL,
        max_length=50,
    )


class ChatResponse(BaseModel):
    answer: str
    session_id: str
    model_name: str


class ConversationCreate(BaseModel):
    title: str = Field(
        default="New conversation",
        max_length=80,
    )

    model_name: str = Field(
        default=DEFAULT_MODEL,
        max_length=50,
    )


# --------------------------------------------------
# Database
# --------------------------------------------------

def get_database_connection():
    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30,
    )

    connection.row_factory = sqlite3.Row

    return connection


def current_time() -> str:
    return datetime.now(
        timezone.utc
    ).isoformat()


def initialize_database():
    with get_database_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                session_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                model_name TEXT NOT NULL
                    DEFAULT 'gemma3:4b',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        # Ù¾Ø±Ø§Ù†Û’ database Ù…ÛŒÚº model_name column Ø´Ø§Ù…Ù„ Ú©Ø±ÛŒÚº
        columns = connection.execute(
            """
            PRAGMA table_info(conversations)
            """
        ).fetchall()

        column_names = {
            column["name"]
            for column in columns
        }

        if "model_name" not in column_names:
            connection.execute(
                """
                ALTER TABLE conversations
                ADD COLUMN model_name TEXT
                NOT NULL DEFAULT 'gemma3:4b'
                """
            )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
            index_messages_session
            ON messages(session_id, id)
            """
        )

        # Ù¾Ø±Ø§Ù†ÛŒ messages Ú©Ùˆ conversation list Ù…ÛŒÚº Ø´Ø§Ù…Ù„ Ú©Ø±ÛŒÚº
        old_sessions = connection.execute(
            """
            SELECT
                session_id,
                MIN(created_at) AS first_time,
                MAX(created_at) AS last_time
            FROM messages
            GROUP BY session_id
            """
        ).fetchall()

        for old_session in old_sessions:
            connection.execute(
                """
                INSERT OR IGNORE INTO conversations (
                    session_id,
                    title,
                    model_name,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    old_session["session_id"],
                    "Previous conversation",
                    DEFAULT_MODEL,
                    old_session["first_time"]
                    or current_time(),
                    old_session["last_time"]
                    or current_time(),
                ),
            )

        connection.commit()


initialize_database()


# --------------------------------------------------
# Validation
# --------------------------------------------------

def clean_message(message: str) -> str:
    cleaned = message.strip()

    if not cleaned:
        raise HTTPException(
            status_code=400,
            detail="Message khali nahi ho sakta.",
        )

    if len(cleaned) > MAX_MESSAGE_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Message maximum "
                f"{MAX_MESSAGE_LENGTH} characters ka ho."
            ),
        )

    return cleaned


def clean_session_id(session_id: str) -> str:
    safe_session_id = "".join(
        character
        for character in session_id.strip()
        if character.isalnum()
        or character in ("-", "_")
    )

    return safe_session_id[:100] or "default"


def validate_model(model_name: str) -> str:
    raw = str(model_name or DEFAULT_MODEL).strip()

    compact = (
        raw.lower()
        .replace("models/", "")
        .replace(" ", "")
        .replace(".", "")
        .replace("-", "")
        .replace("_", "")
        .replace(":", "")
    )

    model_aliases = {
        "gemini35flashlite": "gemini-3.5-flash-lite",
        "gemini35flash": "gemini-3.5-flash",
        "gemini25flashlite": "gemini-3.5-flash-lite",
        "gemini25flash": "gemini-3.5-flash",
    }

    cleaned = model_aliases.get(compact, raw)

    if cleaned not in ALLOWED_MODELS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Invalid model received: {raw}. "
                "Allowed models: "
                + ", ".join(ALLOWED_MODELS.keys())
            ),
        )

    return cleaned


def create_title(message: str) -> str:
    title = " ".join(
        message.strip().split()
    )

    if len(title) > 45:
        return title[:45].rstrip() + "..."

    return title or "New conversation"


# --------------------------------------------------
# Database functions
# --------------------------------------------------

def create_conversation_record(
    session_id: str,
    title: str,
    model_name: str,
):
    timestamp = current_time()

    with get_database_connection() as connection:
        connection.execute(
            """
            INSERT OR IGNORE INTO conversations (
                session_id,
                title,
                model_name,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                session_id,
                title,
                model_name,
                timestamp,
                timestamp,
            ),
        )

        connection.commit()


def ensure_conversation(
    session_id: str,
    first_message: str,
    model_name: str,
):
    title = create_title(first_message)
    timestamp = current_time()

    with get_database_connection() as connection:
        existing = connection.execute(
            """
            SELECT title
            FROM conversations
            WHERE session_id = ?
            """,
            (session_id,),
        ).fetchone()

        if existing is None:
            connection.execute(
                """
                INSERT INTO conversations (
                    session_id,
                    title,
                    model_name,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    title,
                    model_name,
                    timestamp,
                    timestamp,
                ),
            )

        else:
            message_count = connection.execute(
                """
                SELECT COUNT(*) AS total
                FROM messages
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()["total"]

            if (
                message_count == 0
                and existing["title"]
                in (
                    "New conversation",
                    "Previous conversation",
                )
            ):
                connection.execute(
                    """
                    UPDATE conversations
                    SET title = ?
                    WHERE session_id = ?
                    """,
                    (
                        title,
                        session_id,
                    ),
                )

            connection.execute(
                """
                UPDATE conversations
                SET model_name = ?
                WHERE session_id = ?
                """,
                (
                    model_name,
                    session_id,
                ),
            )

        connection.commit()


def save_conversation_messages(
    session_id: str,
    user_message: str,
    assistant_answer: str,
    model_name: str,
):
    ensure_conversation(
        session_id=session_id,
        first_message=user_message,
        model_name=model_name,
    )

    timestamp = current_time()

    with get_database_connection() as connection:
        connection.executemany(
            """
            INSERT INTO messages (
                session_id,
                role,
                content,
                created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            [
                (
                    session_id,
                    "user",
                    user_message,
                    timestamp,
                ),
                (
                    session_id,
                    "assistant",
                    assistant_answer,
                    timestamp,
                ),
            ],
        )

        connection.execute(
            """
            UPDATE conversations
            SET
                model_name = ?,
                updated_at = ?
            WHERE session_id = ?
            """,
            (
                model_name,
                timestamp,
                session_id,
            ),
        )

        connection.commit()


def get_chat_history(
    session_id: str,
    limit: int,
) -> list[dict]:
    with get_database_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                role,
                content,
                created_at
            FROM (
                SELECT
                    id,
                    role,
                    content,
                    created_at
                FROM messages
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
            )
            ORDER BY id ASC
            """,
            (
                session_id,
                limit,
            ),
        ).fetchall()

    return [
        {
            "role": row["role"],
            "content": row["content"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def get_conversations(user_id: str) -> list[dict]:
    with get_database_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                conversations.session_id,
                conversations.title,
                conversations.model_name,
                conversations.created_at,
                conversations.updated_at,
                COUNT(messages.id)
                    AS message_count
            FROM conversations
            LEFT JOIN messages
                ON conversations.session_id
                = messages.session_id
            WHERE conversations.session_id LIKE ?
            GROUP BY conversations.session_id
            ORDER BY conversations.updated_at DESC
            LIMIT 50
            """,
            (f"{user_id}__%",),
        ).fetchall()

    return [
        {
            "session_id": row["session_id"],
            "title": row["title"],
            "model_name": row["model_name"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "message_count": row["message_count"],
        }
        for row in rows
    ]


def get_conversation_model(
    session_id: str,
) -> str:
    with get_database_connection() as connection:
        row = connection.execute(
            """
            SELECT model_name
            FROM conversations
            WHERE session_id = ?
            """,
            (session_id,),
        ).fetchone()

    if row is None:
        return DEFAULT_MODEL

    model_name = row["model_name"]

    if model_name not in ALLOWED_MODELS:
        return DEFAULT_MODEL

    return model_name


def delete_conversation_record(
    session_id: str,
) -> int:
    with get_database_connection() as connection:
        cursor = connection.execute(
            """
            DELETE FROM messages
            WHERE session_id = ?
            """,
            (session_id,),
        )

        connection.execute(
            """
            DELETE FROM conversations
            WHERE session_id = ?
            """,
            (session_id,),
        )

        connection.commit()

        return cursor.rowcount


def delete_all_conversations(user_id: str) -> int:
    with get_database_connection() as connection:
        cursor = connection.execute(
            "DELETE FROM messages WHERE session_id LIKE ?",
            (f"{user_id}__%",),
        )

        connection.execute(
            "DELETE FROM conversations WHERE session_id LIKE ?",
            (f"{user_id}__%",),
        )

        connection.commit()

        return cursor.rowcount


# --------------------------------------------------
# Gemini helpers
# --------------------------------------------------

def build_gemini_prompt(
    session_id: str,
    user_message: str,
) -> str:
    history = get_chat_history(
        session_id=session_id,
        limit=MAX_MEMORY_MESSAGES,
    )

    transcript = []
    for item in history:
        speaker = "User" if item["role"] == "user" else "Assistant"
        transcript.append(f"{speaker}: {item['content']}")

    context = "\n\n".join(transcript)
    return (
        f"Conversation history:\n{context or 'No previous messages.'}\n\n"
        f"{language_instruction(user_message)}\n\n"
        f"Current user message: {user_message}"
    )


# --------------------------------------------------
# Basic routes
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "UQ Local Text AI API chal rahi hai.",
        "default_model": DEFAULT_MODEL,
        "available_models": list(
            ALLOWED_MODELS.keys()
        ),
        "database": str(DATABASE_PATH),
    }


@app.get("/health")
def health():
    try:
        get_gemini_client()

        return {
            "status": "healthy",
            "gemini": "configured",
            "database": "connected",
            "default_model": DEFAULT_MODEL,
            "authentication": "Firebase enabled",
        }

    except Exception as error:
        return {
            "status": "warning",
            "gemini": "not configured",
            "database": "connected",
            "error": str(error),
        }


@app.get("/models")
def list_models():
    return {
        "default_model": DEFAULT_MODEL,
        "models": [
            {
                "id": model_id,
                **model_details,
            }
            for model_id, model_details
            in ALLOWED_MODELS.items()
        ],
    }


# --------------------------------------------------
# Conversations
# --------------------------------------------------

@app.get("/conversations")
def list_all_conversations(current_user: dict = Depends(get_current_user)):
    return {
        "conversations": get_conversations(current_user["uid"]),
    }


@app.post("/conversations")
def create_new_conversation(
    request: ConversationCreate,
    current_user: dict = Depends(get_current_user),
):
    model_name = validate_model(
        request.model_name
    )

    session_id = user_session_id(current_user["uid"], str(uuid4()))

    title = (
        request.title.strip()
        or "New conversation"
    )[:80]

    create_conversation_record(
        session_id=session_id,
        title=title,
        model_name=model_name,
    )

    return {
        "session_id": session_id,
        "title": title,
        "model_name": model_name,
    }


@app.delete("/conversations/{session_id}")
def delete_one_conversation(
    session_id: str,
    current_user: dict = Depends(get_current_user),
):
    safe_session_id = user_session_id(current_user["uid"], session_id)

    deleted_messages = delete_conversation_record(
        safe_session_id
    )

    return {
        "message": "Conversation delete ho gayi.",
        "session_id": safe_session_id,
        "deleted_messages": deleted_messages,
    }


@app.delete("/conversations")
def delete_every_conversation(current_user: dict = Depends(get_current_user)):
    return {
        "message": "Tamam conversations delete ho gayi hain.",
        "deleted_messages": delete_all_conversations(current_user["uid"]),
    }


# --------------------------------------------------
# Normal chat
# --------------------------------------------------

@app.post(
    "/chat",
    response_model=ChatResponse,
)
def chat(request: ChatRequest, current_user: dict = Depends(get_current_user)):
    user_message = clean_message(
        request.message
    )

    session_id = user_session_id(current_user["uid"], request.session_id)

    model_name = validate_model(
        request.model_name
    )

    prompt = build_gemini_prompt(
        session_id=session_id,
        user_message=user_message,
    )

    try:
        response = get_gemini_client().models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.3,
                system_instruction=SYSTEM_PROMPT,
            ),
        )

        answer = (response.text or "").strip()

        if not answer:
            raise RuntimeError(
                "Gemini se empty response mila."
            )

        save_conversation_messages(
            session_id=session_id,
            user_message=user_message,
            assistant_answer=answer,
            model_name=model_name,
        )

        return ChatResponse(
            answer=answer,
            session_id=session_id,
            model_name=model_name,
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Gemini AI error: {error}",
        ) from error


# --------------------------------------------------
# Streaming chat
# --------------------------------------------------

@app.post("/chat/stream")
def stream_chat(request: ChatRequest, current_user: dict = Depends(get_current_user)):
    user_message = clean_message(
        request.message
    )

    session_id = user_session_id(current_user["uid"], request.session_id)

    model_name = validate_model(
        request.model_name
    )

    prompt = build_gemini_prompt(
        session_id=session_id,
        user_message=user_message,
    )

    def generate_response() -> Generator[
        str,
        None,
        None,
    ]:
        complete_answer = ""

        try:
            # Streaming ke dauran client ka reference zinda rehna chahiye.
            # Temporary client garbage-collect hone par request beech mein
            # "client has been closed" error de sakti hai.
            gemini_client = get_gemini_client()

            stream = gemini_client.models.generate_content_stream(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.3,
                    system_instruction=SYSTEM_PROMPT,
                ),
            )

            for chunk in stream:
                text = chunk.text or ""

                if text:
                    complete_answer += text
                    yield text

            if complete_answer.strip():
                save_conversation_messages(
                    session_id=session_id,
                    user_message=user_message,
                    assistant_answer=(
                        complete_answer.strip()
                    ),
                    model_name=model_name,
                )

        except GeneratorExit:
            return

        except Exception as error:
            yield f"\n\nAI error: {error}"

    return StreamingResponse(
        generate_response(),
        media_type="text/plain; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Session-ID": session_id,
            "X-Model-Name": model_name,
        },
    )


# --------------------------------------------------
# History
# --------------------------------------------------

@app.get("/chat/history/{session_id}")
def history(session_id: str, current_user: dict = Depends(get_current_user)):
    safe_session_id = user_session_id(current_user["uid"], session_id)

    return {
        "session_id": safe_session_id,
        "model_name": get_conversation_model(
            safe_session_id
        ),
        "messages": get_chat_history(
            session_id=safe_session_id,
            limit=MAX_HISTORY_MESSAGES,
        ),
    }


@app.delete("/chat/history/{session_id}")
def clear_history(session_id: str, current_user: dict = Depends(get_current_user)):
    safe_session_id = user_session_id(current_user["uid"], session_id)

    return {
        "message": "Conversation clear ho gayi.",
        "session_id": safe_session_id,
        "deleted_messages": (
            delete_conversation_record(
                safe_session_id
            )
        ),
    }


@app.delete("/chat/history")
def clear_all_history(current_user: dict = Depends(get_current_user)):
    return {
        "message": "Tamam history clear ho gayi.",
        "deleted_messages": (
            delete_all_conversations(current_user["uid"])
        ),
    }
