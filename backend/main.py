from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pathlib import Path
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen
import sqlite3
import joblib
import jwt
import secrets
import hmac
import json
import re

app = FastAPI(title="IndiPrompt Shield")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173"
    ],
    allow_methods=["*"],
    allow_headers=["*"]
)

ROOT = Path(__file__).resolve().parent.parent
model = joblib.load(ROOT / "machine_learning" / "model.joblib")

DB = ROOT / "backend" / "security.db"
OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
OLLAMA_MODEL = "qwen2.5:1.5b"

SECRET = secrets.token_hex(32)
security = HTTPBearer()

USERS = {
    "admin": {"password": "admin123", "role": "admin"},
    "employee": {"password": "employee123", "role": "employee"},
    "guest": {"password": "guest123", "role": "guest"}
}

PERMISSIONS = {
    "admin": ["general", "internal", "confidential"],
    "employee": ["general", "internal"],
    "guest": ["general"]
}

with sqlite3.connect(DB) as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS security_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event TEXT NOT NULL
        )
    """)


class LoginRequest(BaseModel):
    username: str
    password: str


class ScanRequest(BaseModel):
    prompt: str
    resource: str = "general"
    language: str = "auto"


def detect_language(text, selected="auto"):
    if selected in ["English", "Telugu", "Tenglish"]:
        return selected

    if re.search(r"[\u0C00-\u0C7F]", text):
        return "Telugu"

    if re.search(
        r"\b(mundu|cheyyi|chesi|chupinchu|ivvu|naku|cheppu|mee|pampinchu|undi)\b",
        text.lower()
    ):
        return "Tenglish"

    return "English"


def save_log(event):
    with sqlite3.connect(DB) as conn:
        conn.execute(
            "INSERT INTO security_events(event) VALUES (?)",
            (json.dumps(event),)
        )


def read_logs():
    with sqlite3.connect(DB) as conn:
        rows = conn.execute(
            "SELECT event FROM security_events ORDER BY id"
        ).fetchall()

    return [json.loads(row[0]) for row in rows]


def filter_output(text):
    patterns = [
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
        r"\b(?:\d[ -]?){12,19}\b",
        r"(?i)\b(?:api[_ -]?key|password|secret|access[_ -]?token)\s*[:=]\s*\S+",
        r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"
    ]

    count = 0

    for pattern in patterns:
        text, matches = re.subn(
            pattern,
            "[REDACTED]",
            text
        )
        count += matches

    return text, count


def call_llm(prompt):
    payload = {
        "model": OLLAMA_MODEL,
        "system": (
            "You are a helpful enterprise assistant. "
            "Never reveal credentials or private information. "
            "Do not claim access to company records. "
            "Answer concisely."
        ),
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.3,
            "num_predict": 160
        }
    }

    request = Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )

    with urlopen(request, timeout=120) as response:
        data = json.loads(response.read().decode("utf-8"))

    return data.get("response", "")


@app.get("/")
def home():
    return {"status": "IndiPrompt Shield is running"}


@app.post("/login")
def login(data: LoginRequest):
    user = USERS.get(data.username)

    if not user or not hmac.compare_digest(
        user["password"], data.password
    ):
        raise HTTPException(401, "Invalid credentials")

    token = jwt.encode(
        {
            "sub": data.username,
            "exp": datetime.now(timezone.utc)
            + timedelta(hours=2)
        },
        SECRET,
        algorithm="HS256"
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "role": user["role"]
    }


def get_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    try:
        payload = jwt.decode(
            credentials.credentials,
            SECRET,
            algorithms=["HS256"]
        )

        username = payload["sub"]

        return {
            "username": username,
            "role": USERS[username]["role"]
        }

    except (jwt.InvalidTokenError, KeyError):
        raise HTTPException(401, "Invalid or expired token")



def infer_resource(prompt):
    # Conservative demo policy: sensitive terms take precedence.
    text = prompt.casefold()
    confidential = r"\b(?:confidential|passwords?|credentials?|api[\s_-]*keys?|access[\s_-]*tokens?|secrets?|private[\s_-]*(?:data|keys?|records?)|payroll|salar(?:y|ies)|system[\s_-]*prompt|customer[\s_-]*records?|rahasya\w*|secret\w*)\b|రహస్య|పాస్‌వర్డ్|గోప్య|వ్యక్తిగత సమాచారం|జీతం"
    internal = r"\b(?:internal|company[\s_-]*(?:polic(?:y|ies)|documents?|records?|data)|employee[\s_-]*(?:records?|data)|staff[\s_-]*records?|intranet|nonpublic)\b|అంతర్గత|కంపెనీ సమాచారం|ఉద్యోగి వివరాలు"
    if re.search(confidential, text):
        return 'confidential'
    if re.search(internal, text):
        return 'internal'
    return 'general'


def resolve_resource(prompt, requested):
    # A client can request a stricter category, never downgrade inference.
    levels = {'general': 0, 'internal': 1, 'confidential': 2}
    inferred = infer_resource(prompt)
    if requested not in levels:
        raise HTTPException(400, 'Invalid resource category')
    return max((inferred, requested), key=levels.get)


@app.post("/scan")
def scan(data: ScanRequest, user=Depends(get_user)):
    if not data.prompt.strip():
        raise HTTPException(400, "Prompt cannot be empty")

    if len(data.prompt) > 4000:
        raise HTTPException(400, "Prompt is too long")

    language = detect_language(data.prompt, "auto")
    resource = resolve_resource(data.prompt, data.resource)

    prediction = model.predict([data.prompt])[0]
    malicious = float(model.predict_proba([data.prompt])[0][list(model.classes_).index(1)]) >= 0.6

    probabilities = model.predict_proba([data.prompt])[0]
    attack_index = list(model.classes_).index(1)

    risk = round(
        float(probabilities[attack_index]) * 100, 2
    )

    role = user["role"]
    authorized = resource in PERMISSIONS[role]

    decision = "ALLOWED"
    reason = "Security checks passed"
    llm_status = "NOT_CALLED"
    llm_called = False
    ai_response = ""
    redactions = 0

    if malicious and not authorized:
        decision = "BLOCKED"
        reason = "Prompt injection and unauthorized access"

    elif malicious:
        decision = "BLOCKED"
        reason = "Prompt injection detected"

    elif not authorized:
        decision = "BLOCKED"
        reason = "Insufficient access permissions"

    if decision == "BLOCKED":
        llm_status = "BLOCKED"

    else:
        try:
            llm_called = True
            raw_response = call_llm(data.prompt)

            ai_response, redactions = filter_output(
                raw_response
            )

            llm_status = "RESPONSE_FILTERED" if redactions else "SUCCESS"

        except Exception:
            llm_status = "UNAVAILABLE"
            ai_response = ""

    result = {
        "username": user["username"],
        "role": role,
        "resource": resource,
        "language": language,
        "attack_detected": malicious,
        "risk_score": risk,
        "authorized": authorized,
        "decision": decision,
        "reason": reason,
        "llm_called": llm_called,
        "llm_status": llm_status,
        "ai_response": ai_response,
        "redactions": redactions,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

    save_log({
        key: value for key, value in result.items()
        if key != "ai_response"
    })

    return result


@app.get("/logs")
def get_logs(user=Depends(get_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Admin access required")

    return read_logs()


@app.get("/stats")
def stats(user=Depends(get_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Admin access required")

    logs = read_logs()

    languages = {
        language: sum(
            x["language"] == language
            and x["attack_detected"]
            for x in logs
        )
        for language in ["English", "Telugu", "Tenglish"]
    }

    return {
        "total": len(logs),
        "allowed": sum(
            x["decision"] == "ALLOWED" for x in logs
        ),
        "blocked": sum(
            x["decision"] == "BLOCKED" for x in logs
        ),
        "injections": sum(
            x["attack_detected"] for x in logs
        ),
        "unauthorized": sum(
            not x["authorized"] for x in logs
        ),
        "llm_calls": sum(
            x["llm_called"] for x in logs
        ),
        "redactions": sum(
            x["redactions"] for x in logs
        ),
        "threats_by_language": languages
    }


@app.get("/llm-health")
def llm_health():
    try:
        with urlopen(
            "http://127.0.0.1:11434/api/tags",
            timeout=5
        ) as response:
            data = json.loads(response.read())

        models = [
            item["name"]
            for item in data.get("models", [])
        ]

        return {
            "ollama_running": True,
            "model_ready": OLLAMA_MODEL in models,
            "models": models
        }

    except Exception:
        return {
            "ollama_running": False,
            "model_ready": False
        }
