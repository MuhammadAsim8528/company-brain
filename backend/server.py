"""
Company Brain (SkillForge) MVP Backend.
Zero-dependency Python 3 server (sqlite3 + http.server) that:
1. Ingests raw company knowledge (.md, .txt, .json, or pasted text).
2. Compiles messy notes/threads into structured draft SKILL.md files (agentskills.io format).
   - Uses an OpenAI-compatible endpoint if OPENAI_API_KEY is set.
   - Falls back to a deterministic local compiler so it works offline with zero setup.
3. Provides a Human-in-the-Loop Approval Inbox API.
4. Exports approved skills directly into hermes-agent-main/skills/company-brain/<slug>/SKILL.md.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
FRONTEND_DIR = PROJECT_DIR / "frontend"
DATA_DIR = PROJECT_DIR / "data"
INBOX_DIR = PROJECT_DIR / "inbox"
ENV_FILE = PROJECT_DIR / ".env"
DB_PATH = DATA_DIR / "company_brain.db"

# Export directly into the attached Hermes Agent repo's skills directory (or override in Docker/cloud)
HERMES_SKILLS_DIR = Path(
    os.getenv("HERMES_SKILLS_DIR", str(PROJECT_DIR.parent / "hermes-agent-main" / "skills" / "company-brain"))
)


def load_env_file() -> None:
    """Lightweight .env loader (no external dependency required)."""
    if not ENV_FILE.is_file():
        return
    for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def get_setting(key: str, default: str = "") -> str:
    try:
        with sqlite3.connect(DB_PATH) as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return row[0] if row else default
    except sqlite3.OperationalError:
        return default


def set_setting(key: str, value: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        conn.commit()


def get_llm_config() -> tuple[str, str, str, str] | None:
    """Return (provider, api_key, base_url, model) respecting interactive UI settings."""
    preferred = get_setting("provider", "auto").strip().lower()
    model_override = get_setting("model", "").strip()
    if preferred == "local":
        return None

    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    if preferred in ("groq", "auto") and groq_key:
        return (
            "groq",
            groq_key,
            os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/"),
            model_override or os.getenv("COMPANY_BRAIN_MODEL", "llama-3.3-70b-versatile"),
        )
    if preferred in ("openai", "auto") and openai_key:
        return (
            "openai",
            openai_key,
            os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            model_override or os.getenv("COMPANY_BRAIN_MODEL", "gpt-4o-mini"),
        )
    return None


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:60] or "company-skill"


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                source_type TEXT NOT NULL DEFAULT 'notes',
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS skills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id INTEGER,
                name TEXT NOT NULL,
                slug TEXT NOT NULL,
                description TEXT NOT NULL,
                body TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                exported_path TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (source_id) REFERENCES sources(id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.commit()


def build_skill_markdown(name: str, description: str, body: str) -> str:
    safe_desc = description.replace("\n", " ").strip()
    return f"---\nname: {slugify(name)}\ndescription: {safe_desc}\n---\n\n{body.strip()}\n"


def compile_skill_locally(title: str, content: str, source_type: str) -> dict[str, str]:
    """Deterministic fallback compiler that extracts steps & rules into SKILL.md format."""
    lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
    action_lines = []
    guardrail_lines = []

    guardrail_keywords = ("never", "do not", "don't", "must not", "always", "only", "require", "approval", "avoid")
    for ln in lines:
        cleaned = re.sub(r"^[-*â€¢\d.)\]]+\s*", "", ln).strip()
        if not cleaned or len(cleaned) < 8:
            continue
        low = cleaned.lower()
        if any(k in low for k in guardrail_keywords):
            guardrail_lines.append(cleaned)
        else:
            action_lines.append(cleaned)

    if not action_lines:
        action_lines = [ln[:240] for ln in lines[:6]]

    steps_md = "\n".join(f"{i + 1}. {step}" for i, step in enumerate(action_lines[:10]))
    if guardrail_lines:
        guardrails_md = "\n".join(f"- {g}" for g in guardrail_lines[:6])
    else:
        guardrails_md = (
            "- Ask for human confirmation before sending external messages or modifying production data.\n"
            "- Log source context and any exceptions clearly."
        )

    skill_name = title.strip() or (lines[0][:50] if lines else "Extracted Company SOP")
    description = f"Compiled from {source_type}: {skill_name}. Use when executing this recurring company workflow."
    body = (
        f"# {skill_name}\n\n"
        f"## When to Use\n"
        f"Trigger this skill whenever a request involves **{skill_name}**.\n\n"
        f"## Procedure\n"
        f"{steps_md}\n\n"
        f"## Guardrails & Rules\n"
        f"{guardrails_md}\n\n"
        f"## Source Reference\n"
        f"- Origin: `{source_type}` â€” *{title}*\n"
        f"- Compiled: {utc_now()}\n"
    )
    return {"name": skill_name, "description": description, "body": body}


NON_CHAT_KEYWORDS = ("whisper", "orpheus", "prompt-guard", "safeguard", "tts", "embed")


def is_chat_model(model_id: str) -> bool:
    low = model_id.lower()
    return not any(k in low for k in NON_CHAT_KEYWORDS)


def compile_skill_with_llm(title: str, content: str, source_type: str) -> tuple[dict[str, str] | None, str | None]:
    """Optional LLM compiler returning (compiled_dict, error_message)."""
    cfg = get_llm_config()
    if not cfg:
        return None, None
    provider, api_key, base_url, model = cfg

    system_prompt = (
        "You convert raw company notes, Slack threads, or SOPs into a single reusable Hermes Agent SKILL.md. "
        "Respond strictly with valid JSON containing keys: name, description, body. "
        "The body must be clean Markdown with sections: When to Use, Procedure, Guardrails & Rules."
    )
    payload = json.dumps(
        {
            "model": model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Source type: {source_type}\nTitle: {title}\n\nContent:\n{content[:8000]}"},
            ],
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "CompanyBrain/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            parsed = json.loads(data["choices"][0]["message"]["content"])
            if all(k in parsed and isinstance(parsed[k], str) for k in ("name", "description", "body")):
                return parsed, None
            return None, f"{provider} ({model}) returned incomplete JSON."
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:300]
        return None, f"{provider} HTTP {exc.code}: {err_body}"
    except (urllib.error.URLError, KeyError, json.JSONDecodeError, TimeoutError) as exc:
        return None, f"{provider} error: {exc}"


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {k: row[k] for k in row.keys()}


class CompanyBrainHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, data: Any) -> None:
        raw = json.dumps(data, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def _serve_static(self, rel_path: str) -> None:
        target = (FRONTEND_DIR / rel_path).resolve()
        if not str(target).startswith(str(FRONTEND_DIR.resolve())) or not target.is_file():
            target = FRONTEND_DIR / "index.html"
        content_types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".json": "application/json; charset=utf-8",
        }
        mime = content_types.get(target.suffix, "application/octet-stream")
        raw = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return  # Keep console clean

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/health":
            cfg = get_llm_config()
            self._send_json(
                HTTPStatus.OK,
                {
                    "status": "ok",
                    "hermes_skills_dir": str(HERMES_SKILLS_DIR),
                    "inbox_dir": str(INBOX_DIR),
                    "llm_enabled": cfg is not None,
                    "llm_provider": cfg[0] if cfg else None,
                    "llm_model": cfg[3] if cfg else None,
                },
            )
            return

        if path == "/api/skills":
            qs = parse_qs(parsed.query)
            status_filter = (qs.get("status", [""])[0] or "").strip().lower()
            query = (qs.get("q", [""])[0] or "").strip().lower()

            sql = """
                SELECT s.*, src.title AS source_title, src.source_type, src.content AS source_content
                FROM skills s
                LEFT JOIN sources src ON s.source_id = src.id
                WHERE 1=1
            """
            params: list[Any] = []
            if status_filter in ("pending", "approved", "rejected"):
                sql += " AND s.status = ?"
                params.append(status_filter)
            if query:
                sql += " AND (LOWER(s.name) LIKE ? OR LOWER(s.description) LIKE ? OR LOWER(s.body) LIKE ?)"
                like = f"%{query}%"
                params.extend([like, like, like])
            sql += " ORDER BY s.updated_at DESC"

            with sqlite3.connect(DB_PATH) as conn:
                conn.row_factory = sqlite3.Row
                rows = [row_to_dict(r) for r in conn.execute(sql, params).fetchall()]
            self._send_json(HTTPStatus.OK, {"skills": rows})
            return

        if path == "/api/settings":
            cfg = get_llm_config()
            self._send_json(
                HTTPStatus.OK,
                {
                    "provider": get_setting("provider", "auto"),
                    "model": get_setting("model", "llama-3.3-70b-versatile"),
                    "groq_key_set": bool(os.getenv("GROQ_API_KEY", "").strip()),
                    "openai_key_set": bool(os.getenv("OPENAI_API_KEY", "").strip()),
                    "active_provider": cfg[0] if cfg else "local",
                    "active_model": cfg[3] if cfg else "local-rule-engine",
                    "hermes_skills_dir": str(HERMES_SKILLS_DIR),
                    "inbox_dir": str(INBOX_DIR),
                },
            )
            return

        if path == "/api/models":
            qs = parse_qs(parsed.query)
            show_all = qs.get("all", ["false"])[0].lower() == "true"
            cfg = get_llm_config()
            if not cfg:
                self._send_json(HTTPStatus.OK, {"provider": "local", "models": ["local-rule-engine"], "live": False})
                return
            provider, api_key, base_url, active_model = cfg
            req = urllib.request.Request(
                f"{base_url}/models",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "User-Agent": "CompanyBrain/1.0",
                },
                method="GET",
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    raw_data = json.loads(resp.read().decode("utf-8"))
                    all_models = sorted(
                        {
                            str(m.get("id", "")).strip()
                            for m in raw_data.get("data", [])
                            if isinstance(m, dict) and m.get("id")
                        }
                    )
                    models = all_models if show_all else [m for m in all_models if is_chat_model(m)]
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "provider": provider,
                            "active_model": active_model,
                            "models": models or all_models,
                            "total_count": len(all_models),
                            "filtered": not show_all,
                            "live": True,
                        },
                    )
            except (urllib.error.URLError, json.JSONDecodeError, TimeoutError) as exc:
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "provider": provider,
                        "active_model": active_model,
                        "models": [active_model],
                        "live": False,
                        "error": str(exc),
                    },
                )
            return

        if path == "/api/inbox/status":
            INBOX_DIR.mkdir(parents=True, exist_ok=True)
            files = [
                item.name
                for item in sorted(INBOX_DIR.iterdir())
                if item.is_file()
                and item.suffix.lower() in (".md", ".txt", ".json")
                and not item.name.startswith(".")
                and item.name.lower() != "readme.md"
            ]
            self._send_json(HTTPStatus.OK, {"count": len(files), "files": files})
            return

        if path == "/api/sources":
            with sqlite3.connect(DB_PATH) as conn:
                conn.row_factory = sqlite3.Row
                rows = [
                    row_to_dict(r)
                    for r in conn.execute("SELECT * FROM sources ORDER BY created_at DESC").fetchall()
                ]
            self._send_json(HTTPStatus.OK, {"sources": rows})
            return

        # Static files
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        self._serve_static(rel)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/webhook/ingest":
            expected_secret = os.getenv("WEBHOOK_SECRET", "").strip()
            if expected_secret:
                provided = (self.headers.get("X-Webhook-Secret", "") or "").strip()
                if provided != expected_secret:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid X-Webhook-Secret header."})
                    return
            try:
                payload = self._read_json()
            except json.JSONDecodeError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON"})
                return

            content = str(payload.get("content") or payload.get("text") or payload.get("body") or "").strip()
            if not content:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Payload must include 'content', 'text', or 'body'."})
                return
            source_type = str(payload.get("source_type") or payload.get("source") or "webhook").strip() or "webhook"
            title = str(payload.get("title") or payload.get("subject") or content.splitlines()[0][:60]).strip()

            now = utc_now()
            llm_result, llm_error = compile_skill_with_llm(title, content, source_type)
            compiled = llm_result or compile_skill_locally(title, content, source_type)
            compiler_used = get_llm_config()[0] if (llm_result and get_llm_config()) else "local"
            slug = slugify(compiled["name"])

            with sqlite3.connect(DB_PATH) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.execute(
                    "INSERT INTO sources (title, source_type, content, created_at) VALUES (?, ?, ?, ?)",
                    (title, source_type, content, now),
                )
                source_id = cur.lastrowid
                cur = conn.execute(
                    """
                    INSERT INTO skills (source_id, name, slug, description, body, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)
                    """,
                    (source_id, compiled["name"], slug, compiled["description"], compiled["body"], now, now),
                )
                skill_id = cur.lastrowid
                conn.commit()
                skill = row_to_dict(
                    conn.execute(
                        """
                        SELECT s.*, src.title AS source_title, src.source_type, src.content AS source_content
                        FROM skills s LEFT JOIN sources src ON s.source_id = src.id
                        WHERE s.id = ?
                        """,
                        (skill_id,),
                    ).fetchone()
                )
            self._send_json(
                HTTPStatus.CREATED,
                {"skill": skill, "compiler": compiler_used, "warning": llm_error},
            )
            return

        if path == "/api/ingest":
            try:
                payload = self._read_json()
            except json.JSONDecodeError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON"})
                return

            title = str(payload.get("title", "")).strip()
            content = str(payload.get("content", "")).strip()
            source_type = str(payload.get("source_type", "notes")).strip() or "notes"
            if not content:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Content is required."})
                return
            if not title:
                title = content.splitlines()[0][:60]

            now = utc_now()
            llm_result, llm_error = compile_skill_with_llm(title, content, source_type)
            compiled = llm_result or compile_skill_locally(title, content, source_type)
            compiler_used = get_llm_config()[0] if (llm_result and get_llm_config()) else "local"
            slug = slugify(compiled["name"])

            with sqlite3.connect(DB_PATH) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.execute(
                    "INSERT INTO sources (title, source_type, content, created_at) VALUES (?, ?, ?, ?)",
                    (title, source_type, content, now),
                )
                source_id = cur.lastrowid
                cur = conn.execute(
                    """
                    INSERT INTO skills (source_id, name, slug, description, body, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)
                    """,
                    (source_id, compiled["name"], slug, compiled["description"], compiled["body"], now, now),
                )
                skill_id = cur.lastrowid
                conn.commit()
                skill = row_to_dict(
                    conn.execute(
                        """
                        SELECT s.*, src.title AS source_title, src.source_type, src.content AS source_content
                        FROM skills s LEFT JOIN sources src ON s.source_id = src.id
                        WHERE s.id = ?
                        """,
                        (skill_id,),
                    ).fetchone()
                )

            self._send_json(
                HTTPStatus.CREATED,
                {"skill": skill, "compiler": compiler_used, "warning": llm_error},
            )
            return

        if path == "/api/settings":
            try:
                payload = self._read_json()
            except json.JSONDecodeError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON"})
                return
            if "provider" in payload:
                set_setting("provider", str(payload["provider"]).strip().lower())
            if "model" in payload:
                set_setting("model", str(payload["model"]).strip())
            cfg = get_llm_config()
            self._send_json(
                HTTPStatus.OK,
                {
                    "provider": get_setting("provider", "auto"),
                    "model": get_setting("model", "llama-3.3-70b-versatile"),
                    "active_provider": cfg[0] if cfg else "local",
                    "active_model": cfg[3] if cfg else "local-rule-engine",
                },
            )
            return

        if path == "/api/inbox/scan":
            INBOX_DIR.mkdir(parents=True, exist_ok=True)
            ingested = []
            for item in sorted(INBOX_DIR.iterdir()):
                if not item.is_file() or item.suffix.lower() not in (".md", ".txt", ".json"):
                    continue
                if item.name.startswith(".") or item.name.lower() == "readme.md":
                    continue
                text = item.read_text(encoding="utf-8", errors="replace").strip()
                if not text:
                    continue
                title = item.stem.replace("-", " ").replace("_", " ").title()
                now = utc_now()
                llm_result, _llm_error = compile_skill_with_llm(title, text, "inbox-file")
                compiled = llm_result or compile_skill_locally(title, text, "inbox-file")
                slug = slugify(compiled["name"])
                with sqlite3.connect(DB_PATH) as conn:
                    cur = conn.execute(
                        "INSERT INTO sources (title, source_type, content, created_at) VALUES (?, ?, ?, ?)",
                        (title, "inbox-file", text, now),
                    )
                    source_id = cur.lastrowid
                    conn.execute(
                        """
                        INSERT INTO skills (source_id, name, slug, description, body, status, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)
                        """,
                        (source_id, compiled["name"], slug, compiled["description"], compiled["body"], now, now),
                    )
                conn.commit()
                processed_dir = INBOX_DIR / "processed"
                processed_dir.mkdir(exist_ok=True)
                item.replace(processed_dir / item.name)
                ingested.append(title)
            self._send_json(HTTPStatus.OK, {"ingested": ingested, "count": len(ingested)})
            return

        match_approve = re.fullmatch(r"/api/skills/(\d+)/approve", path)
        if match_approve:
            skill_id = int(match_approve.group(1))
            with sqlite3.connect(DB_PATH) as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute("SELECT * FROM skills WHERE id = ?", (skill_id,)).fetchone()
                if not row:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Skill not found"})
                    return
                slug = slugify(row["name"])
                skill_dir = HERMES_SKILLS_DIR / slug
                skill_dir.mkdir(parents=True, exist_ok=True)
                out_file = skill_dir / "SKILL.md"
                out_file.write_text(
                    build_skill_markdown(row["name"], row["description"], row["body"]),
                    encoding="utf-8",
                )
                now = utc_now()
                conn.execute(
                    "UPDATE skills SET status = 'approved', slug = ?, exported_path = ?, updated_at = ? WHERE id = ?",
                    (slug, str(out_file), now, skill_id),
                )
                conn.commit()
                updated = row_to_dict(
                    conn.execute(
                        """
                        SELECT s.*, src.title AS source_title, src.source_type, src.content AS source_content
                        FROM skills s LEFT JOIN sources src ON s.source_id = src.id
                        WHERE s.id = ?
                        """,
                        (skill_id,),
                    ).fetchone()
                )
            self._send_json(HTTPStatus.OK, {"skill": updated})
            return

        match_recompile = re.fullmatch(r"/api/skills/(\d+)/recompile", path)
        if match_recompile:
            skill_id = int(match_recompile.group(1))
            with sqlite3.connect(DB_PATH) as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute(
                    """
                    SELECT s.*, src.title AS source_title, src.source_type, src.content AS source_content
                    FROM skills s LEFT JOIN sources src ON s.source_id = src.id
                    WHERE s.id = ?
                    """,
                    (skill_id,),
                ).fetchone()
                if not row:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Skill not found"})
                    return
                src_title = row["source_title"] or row["name"]
                src_type = row["source_type"] or "notes"
                src_content = row["source_content"] or row["body"]
                llm_result, llm_error = compile_skill_with_llm(src_title, src_content, src_type)
                compiled = llm_result or compile_skill_locally(src_title, src_content, src_type)
                compiler_used = get_llm_config()[0] if (llm_result and get_llm_config()) else "local"
                now = utc_now()
                slug = slugify(compiled["name"])
                conn.execute(
                    "UPDATE skills SET name = ?, slug = ?, description = ?, body = ?, updated_at = ? WHERE id = ?",
                    (compiled["name"], slug, compiled["description"], compiled["body"], now, skill_id),
                )
                conn.commit()
                updated = row_to_dict(
                    conn.execute(
                        """
                        SELECT s.*, src.title AS source_title, src.source_type, src.content AS source_content
                        FROM skills s LEFT JOIN sources src ON s.source_id = src.id
                        WHERE s.id = ?
                        """,
                        (skill_id,),
                    ).fetchone()
                )
            self._send_json(
                HTTPStatus.OK,
                {"skill": updated, "compiler": compiler_used, "warning": llm_error},
            )
            return

        match_reject = re.fullmatch(r"/api/skills/(\d+)/reject", path)
        if match_reject:
            skill_id = int(match_reject.group(1))
            with sqlite3.connect(DB_PATH) as conn:
                conn.row_factory = sqlite3.Row
                row = conn.execute("SELECT * FROM skills WHERE id = ?", (skill_id,)).fetchone()
                if not row:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Skill not found"})
                    return
                now = utc_now()
                conn.execute(
                    "UPDATE skills SET status = 'rejected', updated_at = ? WHERE id = ?",
                    (now, skill_id),
                )
                conn.commit()
                updated = row_to_dict(
                    conn.execute(
                        """
                        SELECT s.*, src.title AS source_title, src.source_type, src.content AS source_content
                        FROM skills s LEFT JOIN sources src ON s.source_id = src.id
                        WHERE s.id = ?
                        """,
                        (skill_id,),
                    ).fetchone()
                )
            self._send_json(HTTPStatus.OK, {"skill": updated})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_DELETE(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        match = re.fullmatch(r"/api/skills/(\d+)", parsed.path)
        if not match:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        skill_id = int(match.group(1))
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM skills WHERE id = ?", (skill_id,)).fetchone()
            if not row:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Skill not found"})
                return
            exported_path = row["exported_path"]
            if exported_path:
                exp_file = Path(exported_path)
                if exp_file.is_file():
                    exp_file.unlink(missing_ok=True)
                    if exp_file.parent.is_dir() and not any(exp_file.parent.iterdir()):
                        exp_file.parent.rmdir()
            conn.execute("DELETE FROM skills WHERE id = ?", (skill_id,))
            conn.commit()
        self._send_json(HTTPStatus.OK, {"deleted": skill_id})

    def do_PATCH(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        match = re.fullmatch(r"/api/skills/(\d+)", parsed.path)
        if not match:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        skill_id = int(match.group(1))
        try:
            payload = self._read_json()
        except json.JSONDecodeError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON"})
            return

        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM skills WHERE id = ?", (skill_id,)).fetchone()
            if not row:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Skill not found"})
                return
            name = str(payload.get("name", row["name"])).strip() or row["name"]
            description = str(payload.get("description", row["description"])).strip() or row["description"]
            body = str(payload.get("body", row["body"])).strip() or row["body"]
            slug = slugify(name)
            now = utc_now()
            conn.execute(
                "UPDATE skills SET name = ?, slug = ?, description = ?, body = ?, updated_at = ? WHERE id = ?",
                (name, slug, description, body, now, skill_id),
            )
            conn.commit()
            updated = row_to_dict(
                conn.execute(
                    """
                    SELECT s.*, src.title AS source_title, src.source_type, src.content AS source_content
                    FROM skills s LEFT JOIN sources src ON s.source_id = src.id
                    WHERE s.id = ?
                    """,
                    (skill_id,),
                ).fetchone()
            )
        self._send_json(HTTPStatus.OK, {"skill": updated})


def run_server(port: int = 8765) -> None:
    load_env_file()
    init_db()
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    host = os.getenv("HOST", "127.0.0.1")
    server = ThreadingHTTPServer((host, port), CompanyBrainHandler)
    cfg = get_llm_config()
    print(f"Company Brain (SkillForge) running at http://{host}:{port}")
    print(f"Compiler: {cfg[0] + ' (' + cfg[3] + ')' if cfg else 'local fallback (set GROQ_API_KEY in .env)'}")
    print(f"Live inbox folder: {INBOX_DIR}")
    print(f"Approved skills export to: {HERMES_SKILLS_DIR}")
    server.serve_forever()


if __name__ == "__main__":
    run_server(int(os.getenv("PORT", "8765")))
