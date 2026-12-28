import json
import os
import sqlite3
from pathlib import Path

from . import conversation, sources

LIMIT = 12000
MESSAGES = 600


def _json(raw):
    try:
        value = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def opencode_db():
    data = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    path = Path(data) / "opencode" / "opencode.db"
    return path if path.is_file() else None


def _connect(path):
    return sqlite3.connect(f"file:{str(path).replace(chr(92), '/')}?mode=ro", uri=True, timeout=2)


def opencode(session, cwd=""):
    db = opencode_db()
    if not db or not session:
        return None
    with _connect(db) as conn:
        if conn.execute("select 1 from sqlite_master where name = 'session_part'").fetchone():
            found = _opencode_2(conn, session, cwd)
            if found or not conn.execute("select 1 from sqlite_master where name = 'message'").fetchone():
                return found
        messages = conn.execute("select id, data from message where session_id = ? order by time_created desc limit ?", (session, MESSAGES)).fetchall()
        if not messages:
            return None
        parts = {}
        for pid, mid, data in conn.execute("select id, message_id, data from part where session_id = ? order by time_created", (session,)):
            parts.setdefault(mid, []).append(_json(data))
    out = []
    for mid, data in reversed(messages):
        role = _json(data).get("role")
        for part in parts.get(mid, []):
            kind = part.get("type")
            if kind == "text" and role in ("user", "assistant") and not part.get("synthetic"):
                found = conversation._said(role, str(part.get("text") or ""), LIMIT)
                if found:
                    out.append(found)
            elif kind == "reasoning" and str(part.get("text") or "").strip():
                out.append({"role": "thinking", "text": part["text"][:LIMIT]})
            elif kind == "compaction":
                out.append({"role": "compact", "trigger": "auto" if part.get("auto") else "manual", "before": 0, "after": 0})
            elif kind == "tool":
                out.extend(_opencode_tool(part, cwd))
    return out


def _opencode_2(conn, session, cwd):
    rows = conn.execute("select id, type, data from session_message where session_id = ? order by seq desc limit ?", (session, MESSAGES)).fetchall()
    parts, out = {}, []
    for mid, data in conn.execute("select message_id, data from session_part where session_id = ? order by ordinal", (session,)):
        parts.setdefault(mid, []).append(_json(data))
    for mid, kind, data in reversed(rows):
        data = _json(data)
        if kind == "user":
            out.append(conversation._said("user", str(data.get("text") or ""), LIMIT))
        elif kind == "compaction":
            out.append({"role": "compact", "trigger": "manual" if data.get("reason") == "manual" else "auto", "before": 0, "after": 0})
        elif kind == "assistant":
            for part in parts.get(mid) or data.get("content") or []:
                text = str(part.get("text") or "")
                if part.get("type") == "text":
                    out.append(conversation._said("assistant", text, LIMIT))
                elif part.get("type") == "reasoning" and text.strip():
                    out.append({"role": "thinking", "text": text[:LIMIT]})
                elif part.get("type") == "tool" and isinstance(part.get("state"), dict):
                    state = part["state"]
                    error = state["error"].get("message") if isinstance(state.get("error"), dict) else None
                    out.extend(_opencode_tool({"tool": part.get("name"), "callID": part.get("id"),
                                               "state": {**state, "output": state.get("content"), "error": error}}, cwd))
    return [entry for entry in out if entry] or None


def _opencode_tool(part, cwd):
    state = part.get("state") if isinstance(part.get("state"), dict) else {}
    args, call = _json(state.get("input")) if isinstance(state.get("input"), str) else state.get("input"), str(part.get("callID") or "")
    if part.get("tool") == "question" and conversation._questions(args):
        answers = _json(state.get("metadata")).get("answers") if isinstance(state.get("metadata"), (dict, str)) else None
        questions = conversation._questions(args)
        given = {q["question"]: ", ".join(a) if isinstance(a, list) else a for q, a in zip(questions, answers)} if isinstance(answers, list) else None
        yield {"role": "ask", "id": call, "questions": questions, "answers": given if state.get("status") == "completed" else None}
        return
    entry = conversation._tool(part.get("tool") or "", args, call, cwd)
    if entry:
        yield entry
        if state.get("status") in ("completed", "error"):
            yield {"role": "result", "id": call, "text": conversation._result_text(state.get("output") or state.get("error")),
                   "error": state.get("status") == "error"}


def _gemini_records(path):
    """Messages of a Gemini chat file in order. The JSONL file re-appends a whole message on each update, so the last copy of an id wins."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if path.endswith(".jsonl") and size > conversation.MAX_BYTES:
            f.seek(size - conversation.MAX_BYTES)
            f.readline()
        raw = f.read()
    if not path.endswith(".jsonl"):
        data = _json(raw)
        return [m for m in data.get("messages") or [] if isinstance(m, dict)]
    order, by_id = [], {}
    for line in raw.split(b"\n"):
        o = _json(line)
        if "$rewindTo" in o:
            cut = o["$rewindTo"]
            if cut in order:
                for gone in order[order.index(cut):]:
                    by_id.pop(gone, None)
                order = order[:order.index(cut)]
        elif o.get("id") and o.get("type"):
            if o["id"] not in by_id:
                order.append(o["id"])
            by_id[o["id"]] = o
    return [by_id[i] for i in order]


def _gemini_ask(call, args):
    questions = conversation._questions(args)
    if not questions:
        return None
    given = None
    if call.get("status") == "success":
        output = ""
        for part in call.get("result") or []:
            response = part.get("functionResponse", {}).get("response") if isinstance(part, dict) else None
            output = (response or {}).get("output") or output
        answers = _json(output).get("answers")
        if isinstance(answers, dict):
            given = {q["question"]: str(answers.get(str(i)) or "") for i, q in enumerate(questions)}
    return {"role": "ask", "id": str(call.get("id") or ""), "questions": questions, "answers": given}


def gemini(path, cwd=""):
    """Entries of a Gemini CLI session. Thoughts are reasoning, `content` is the answer, tool calls carry their result."""
    out = []
    for m in _gemini_records(path):
        kind = m.get("type")
        if kind == "user":
            found = conversation._said("user", sources.gemini_text(m), LIMIT)
            if found:
                out.append(found)
        elif kind == "gemini":
            for thought in m.get("thoughts") or []:
                text = "\n".join(x for x in (thought.get("subject"), thought.get("description")) if x) if isinstance(thought, dict) else ""
                if text.strip():
                    out.append({"role": "thinking", "text": text[:LIMIT]})
            for call in m.get("toolCalls") or []:
                if not isinstance(call, dict):
                    continue
                args = call.get("args")
                asked = _gemini_ask(call, args) if call.get("name") == "ask_user" else None
                if asked:
                    out.append(asked)
                    continue
                entry = conversation._tool(call.get("name") or "", args, call.get("id"), cwd)
                if not entry:
                    continue
                out.append(entry)
                if call.get("status") in ("success", "error", "cancelled"):
                    text = call.get("resultDisplay") if isinstance(call.get("resultDisplay"), str) else ""
                    for part in call.get("result") or []:
                        response = part.get("functionResponse", {}).get("response") if isinstance(part, dict) else None
                        text = text or str((response or {}).get("output") or (response or {}).get("error") or "")
                    out.append({"role": "result", "id": str(call.get("id") or ""), "text": conversation._result_text(text),
                                "error": call.get("status") != "success"})
            found = conversation._said("assistant", sources.gemini_text(m), LIMIT)
            if found:
                out.append(found)
    return out


def copilot(path, cwd=""):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if size > conversation.MAX_BYTES:
            f.seek(size - conversation.MAX_BYTES)
            f.readline()
        body = f.read()
    out = []
    for raw in body.split(b"\n"):
        if not (b'"user.message"' in raw or b'"assistant.message"' in raw or b'"tool.execution_' in raw):
            continue
        try:
            o = json.loads(raw)
            data = o["data"]
        except (ValueError, KeyError, TypeError):
            continue
        kind = o.get("type")
        if kind in ("user.message", "assistant.message") and isinstance(data.get("content"), str):
            found = conversation._said(kind.split(".")[0] if kind == "user.message" else "assistant", data["content"], LIMIT)
            if found:
                out.append(found)
        elif kind == "assistant.message" and isinstance(data.get("reasoningText"), str) and data["reasoningText"].strip():
            out.append({"role": "thinking", "text": data["reasoningText"][:LIMIT]})
        elif kind == "tool.execution_start" and data.get("toolName") != "rename_chat":
            entry = conversation._tool(data.get("toolName") or "", data.get("arguments"), data.get("toolCallId"), cwd)
            if entry:
                out.append(entry)
        elif kind == "tool.execution_complete":
            result = data.get("result")
            text = result.get("content") if isinstance(result, dict) else result
            out.append({"role": "result", "id": str(data.get("toolCallId") or ""), "text": conversation._result_text(text),
                        "error": data.get("success") is False})
    return out
