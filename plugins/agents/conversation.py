import json
import os
import re
from functools import lru_cache

from dashhub.core import i18n

from . import edits, pictures, progress, tools

MAX_BYTES = 6 << 20
MAX_ENTRIES = 150
TEXT = 3000
RESULT = 600
STRIP = 12
TITLE = 200
COMMAND = 2000
HIDDEN = ("<environment_context>", "<user_instructions>", "<permissions", "# AGENTS.md", "<system-reminder>", "<external_",
          "<command-", "<local-command", "<task-notification>", "<turn_aborted>", "<subagent_notification>", "<agent-message")
EXIT = re.compile(r"(?:exit code|exited with code)[:\s]+(-?\d+)", re.I)
RELAY = re.compile(r'<relay\s[^>]*?from="([^"]*)"[^>]*>(.*?)(?:<note>(.*?)</note>|$)', re.S)
MARKDOWN_CODE = r"(?P<code>(?P<fence>`+|~{3,})(?![`~]).*?(?P=fence)(?![`~]))"
USER_MARKUP = re.compile(
    MARKDOWN_CODE
    + r"|<(?P<tag>system-reminder|command-[\w-]+|local-command-[\w-]+|ide_[\w-]+|environment_context|user_instructions|"
    r"(?:environments|apps|catalog_apps|skills|plugins)_instructions|collaboration_mode|permissions|task-notification|turn_aborted|"
    r"subagent_notification|agent-message|system-note|wake|hook_context|external_[\w-]+)(?:\s+[^>]*)?>.*?</(?P=tag)>"
    r"|<pasted_content(?:[ \t]+[^>\r\n]*)?>(?P<paste>.*?)</pasted_content(?:[ \t]+[^>\r\n]*)?>"
    r"|<send_user_message_question_reply>(?P<reply>.*?)</send_user_message_question_reply>", re.S)
CODEX_MARKUP = re.compile(
    MARKDOWN_CODE
    + r'|^[ \t]*(?:<oai-mem-citation>.*?</oai-mem-citation>|::browser-complete\{title="[^\r\n]*"\}|</?proposed_plan>)[ \t]*\r?$', re.S | re.M)


def _codex_answers(body):
    try:
        replies = json.loads(body)
    except ValueError:
        return body
    if not isinstance(replies, list) or not all(isinstance(r, dict) and isinstance(r.get("question"), str)
                                               and isinstance(r.get("answer"), str) for r in replies):
        return body
    return "\n\n".join(f"{r['question']}\n\n{r['answer']}" for r in replies)


def _without_tags(text):
    def replace(match):
        if match["reply"] is not None:
            return _codex_answers(match["reply"])
        if match["paste"] is not None:
            return match["paste"]
        return match["code"] or " "

    return USER_MARKUP.sub(replace, text)


def _result_text(content):
    if isinstance(content, list):
        content = "\n".join(str(block.get("text", "")) for block in content if isinstance(block, dict))
    return str(content or "").strip()[:RESULT]


def codex_output(output):
    failed = False
    if isinstance(output, str) and output.startswith("{"):
        try:
            parsed = json.loads(output)
            if isinstance(parsed, dict):
                code = (parsed.get("metadata") or {}).get("exit_code") if isinstance(parsed.get("metadata"), dict) else None
                failed = isinstance(code, int) and code != 0
                output = parsed.get("output", output)
        except ValueError:
            pass
    if isinstance(output, dict):
        output = output.get("content") or output.get("output")
    text = _result_text(output)
    match = EXIT.search(text[:300])
    return text, failed or bool(match and match.group(1) != "0")


def _tool(name, args, call_id, cwd):
    found = tools.describe(name, args, cwd)
    if not found:
        return None
    title, sub, icon = found
    line = tools.shell_call(name, args)
    return {"role": "tool", "id": str(call_id or ""), "name": str(name)[:60], "text": title[:300], "sub": sub[:300],
            "icon": icon, "state": "running", "act": tools.act(name, args), **({"command": line[:COMMAND]} if line else {})}


def _files(entry, args, cwd):
    """The files a call writes, for the summary of a sub-agent."""
    if entry["role"] == "tool" and entry["act"] == "write" and "command" not in entry:
        entry["files"] = [[tools.relative(c.file, cwd), c.added, c.removed] for c in edits.from_tool(args)[:20]]
    return entry


def _said(role, text, limit):
    """A message as shown, or None for one the agent harness wrote (reminders, hand-backs). A relay note shows as its note."""
    relay = RELAY.match(text.lstrip()) if role == "user" else None
    if relay:
        return {"role": role, "text": (relay.group(3) or "").strip()[:limit], "relay": relay.group(1)[:40]} if relay.group(3) else None
    if role == "user":
        cleaned = _without_tags(text)
        if cleaned != text:
            text = cleaned.strip()
    return {"role": role, "text": text[:limit]} if text.strip() and not text.lstrip().startswith(HIDDEN) else None


def _questions(args):
    out = []
    for q in (args.get("questions") if isinstance(args, dict) else None) or []:
        if isinstance(q, dict) and q.get("question"):
            out.append({"question": str(q["question"])[:400], "header": str(q.get("header") or "")[:40], "multi": bool(q.get("multiSelect")),
                        "options": [{"label": str(x.get("label") or "")[:120], "description": str(x.get("description") or "")[:300]}
                                    for x in q.get("options") or [] if isinstance(x, dict)][:8]})
    return out[:6]


def _claude(o, cwd="", limit=TEXT):
    if o.get("type") == "system" and o.get("subtype") == "compact_boundary":
        meta = o.get("compactMetadata") if isinstance(o.get("compactMetadata"), dict) else {}
        yield {"role": "compact", "trigger": str(meta.get("trigger") or "auto")[:12],
               "before": int(meta.get("preTokens") or 0), "after": int(meta.get("postTokens") or 0)}
        return
    message = o.get("message") if isinstance(o.get("message"), dict) else {}
    role, content = message.get("role") or o.get("type"), message.get("content")
    if role not in ("user", "assistant") or o.get("isCompactSummary"):
        return
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    for block in content if isinstance(content, list) else ():
        kind = block.get("type") if isinstance(block, dict) else None
        if kind == "text" and not o.get("isMeta"):
            found = _said(role, str(block.get("text", "")), limit)
            if found:
                yield found
        elif kind == "thinking" and str(block.get("thinking", "")).strip():
            yield {"role": "thinking", "text": block["thinking"][:limit]}
        elif kind == "tool_use" and block.get("name") == "AskUserQuestion" and _questions(block.get("input")):
            yield {"role": "ask", "id": str(block.get("id") or ""), "questions": _questions(block.get("input")), "answers": None}
        elif kind == "tool_use" and block.get("name") == "ExitPlanMode" and isinstance(block.get("input"), dict) and block["input"].get("plan"):
            yield {"role": "plan", "id": str(block.get("id") or ""), "text": str(block["input"]["plan"])[:limit], "state": "running"}
        elif kind == "tool_use" and block.get("name") == "SubagentHandback" and isinstance(block.get("input"), dict):
            yield {"role": "assistant", "text": str(block["input"].get("message") or "")[:12000], "final": True}
        elif kind == "tool_use":
            entry = _tool(block.get("name", ""), block.get("input"), block.get("id"), cwd)
            if entry:
                yield _files(entry, block.get("input"), cwd) if o.get("isSidechain") else entry
        elif kind == "tool_result":
            found = o.get("toolUseResult")
            answers = found.get("answers") if isinstance(found, dict) and isinstance(found.get("answers"), dict) else None
            yield {"role": "result", "id": str(block.get("tool_use_id") or ""), "text": _result_text(block.get("content")),
                   "error": bool(block.get("is_error")), "answers": answers}


def _codex(o, cwd="", limit=TEXT):
    if o.get("type") != "response_item" or not isinstance(o.get("payload"), dict):
        return
    p = o["payload"]
    kind = p.get("type")
    if kind == "message" and p.get("role") in ("user", "assistant"):
        text = "\n".join(str(c.get("text", "")) for c in p.get("content") or [] if isinstance(c, dict)).strip()
        if p["role"] == "assistant":
            text = CODEX_MARKUP.sub(lambda match: match["code"] or "", text).strip()
        found = _said(p["role"], text, limit)
        if found:
            yield {**found, "phase": str(p.get("phase") or "")}
    elif kind == "reasoning":
        text = "\n".join(str(c.get("text", "")) for c in p.get("summary") or [] if isinstance(c, dict)).strip()
        if text:
            yield {"role": "thinking", "text": text[:limit]}
    elif kind in ("function_call", "custom_tool_call", "local_shell_call"):
        entry = _tool(p.get("name") or "shell", p.get("arguments") or p.get("input") or p.get("action"), p.get("call_id"), cwd)
        if entry:
            yield entry
    elif kind in ("function_call_output", "custom_tool_call_output"):
        text, failed = codex_output(p.get("output"))
        yield {"role": "result", "id": str(p.get("call_id") or ""), "text": text, "error": failed}


def _link(found, calls, early):
    """Attach results to their call by id. A result that comes before its call waits in `early`."""
    for e in found:
        if e["role"] in ("tool", "ask", "plan"):
            if e["id"] and e["id"] in calls:
                continue
            calls[e["id"]] = e
            if e["id"] in early:
                _finish(e, early.pop(e["id"]))
            yield e
        elif e["role"] == "result" and e.get("id"):
            call = calls.get(e["id"])
            if call:
                _finish(call, e)
            else:
                early[e["id"]] = e
        else:
            yield e


def _finish(call, result):
    if call["role"] == "ask":
        given = result.get("answers") or {}
        call["answers"] = {q["question"]: (None if str(given.get(q["question"]) or "").startswith("[User did not") else given.get(q["question"]))
                           for q in call["questions"]} if given else {}
        return
    call.update(state="error" if result["error"] else "done", result=result["text"])
    if result.get("pictures"):
        call["pictures"] = [{**p, "name": p["name"] or call["text"]} for p in result["pictures"]]


def _new(e, said):
    """False for a user message already seen (Claude logs the same prompt twice when it is queued)."""
    if e["role"] != "user" or not e["text"]:
        return True
    key = e["text"].strip()[:200]
    if key in said:
        return False
    said.add(key)
    return True


SKIPPED = (b'{"type":"api-request', b'{"type":"atis', b'{"type":"file-history', b'{"type":"queue', b'{"type":"world_state')


def _item(e):
    return {"text": e["text"], "sub": e.get("command") or e.get("sub", ""), "icon": e.get("icon", ""), "act": e.get("act", ""), "at": e.get("at", 0)}


def _group(entries):
    """The main conversation: tool calls fold into one line per run, and the last text before the next prompt is the answer."""
    out = []
    for e in entries:
        if e["role"] in ("tool", "result"):
            if out and out[-1]["role"] == "actions":
                out[-1]["n"] += e["role"] == "tool"
                if e["role"] == "tool" and len(out[-1]["items"]) < 8:
                    out[-1]["items"].append(_item(e))
                out[-1]["failed"] += bool(e["role"] == "result" and e.get("error"))
            elif e["role"] == "tool":
                out.append({"role": "actions", "n": 1, "failed": 0, "items": [_item(e)]})
            if e.get("pictures"):
                out[-1]["pictures"] = [*out[-1].get("pictures", []), *e["pictures"]][-STRIP:]
            continue
        out.append(e)
    answered = True
    for e in reversed(out):
        if e["role"] == "user":
            answered = True
        elif e["role"] in ("actions", "ask", "plan"):
            answered = False
        elif e["role"] == "assistant":
            e["final"] = answered and e.get("phase") != "commentary"
            answered = False
    for e in out:
        e.pop("id", None)
        e.pop("phase", None)
    return out


def shape(entries):
    calls, early, said, out = {}, {}, set(), []
    for e in _link(entries, calls, early):
        if _new(e, said):
            out.append(e)
    out = _group(out)
    return out[-MAX_ENTRIES:], len(out) > MAX_ENTRIES


def read(path, cwd="", main=False, local=True):
    limit = 12000 if main else TEXT
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        first = f.readline(1 << 20)
        if size > MAX_BYTES:
            f.seek(size - MAX_BYTES)
            f.readline()
        at = f.tell() if size > MAX_BYTES else 0
        body = f.read()
    entries, opening, said, calls, early = [], [], set(), {}, {}
    for n, raw in enumerate([first, *body.split(b"\n")] if size > MAX_BYTES else (first + body).split(b"\n")):
        here = 0 if n == 0 else at
        if n or size <= MAX_BYTES:
            at += len(raw) + 1
        if raw.startswith(SKIPPED):
            continue
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(o, dict):
            continue
        shown = pictures.attach(_codex(o, cwd, limit) if "payload" in o else _claude(o, cwd, limit), o, here, cwd, local)
        shown = [{**e, "at": round(progress.stamp(o.get("timestamp")))} if e["role"] == "tool" else e for e in shown]
        found = [e for e in _link(shown, calls, early) if _new(e, said)]
        if n == 0 and size > MAX_BYTES:
            opening = found[:1]
        else:
            entries.extend(found)
    if main:
        entries = _group(entries)
    cut = len(entries) > MAX_ENTRIES or bool(opening)
    task = opening or [e for e in entries[:3] if e["role"] == "user"][:1]
    entries = entries[-MAX_ENTRIES:]
    if task and task[0] not in entries:
        entries = task + entries
    return entries, cut


@lru_cache(maxsize=4)
def _answer(path, stamp, cwd, main, local, language):
    messages, cut = read(path, cwd, main, local)
    return json.dumps({"messages": messages, "cut": cut})


def answer(path, cwd="", main=False, local=True):
    found = os.stat(path)
    return _answer(path, (found.st_mtime_ns, found.st_size), cwd, main, local, i18n.current())


def first_words(text, limit=80):
    text = " ".join(_without_tags(str(text or "")).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _user_text(o):
    if "payload" in o:
        p = o["payload"] if isinstance(o["payload"], dict) else {}
        is_user, content = o.get("type") == "response_item" and p.get("type") == "message" and p.get("role") == "user", p.get("content")
    else:
        message = o.get("message") if isinstance(o.get("message"), dict) else {}
        is_user = message.get("role") == "user" and not (o.get("isMeta") or o.get("isCompactSummary"))
        content = message.get("content")
    if not is_user:
        return ""
    if isinstance(content, list):
        content = "\n".join(str(c.get("text", "")) for c in content if isinstance(c, dict) and c.get("type") in ("text", "input_text"))
    return _without_tags(str(content or "")).strip()


def first_user(lines):
    for raw in lines:
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        text = _user_text(o) if isinstance(o, dict) else ""
        relay = RELAY.match(text)
        if relay:
            text = relay.group(3) or ""
        if text and not text.startswith(HIDDEN):
            return first_words(text, TITLE)
    return None


def relayed_by(raw):
    try:
        relay = RELAY.match(_user_text(json.loads(raw)))
    except (ValueError, TypeError):
        return None
    return relay.group(1)[:40] if relay else None


def readable(path):
    """True when a sub-agent transcript holds at least one message to show (some only log API requests)."""
    try:
        with open(path, "rb") as f:
            head = f.read(1 << 18)
    except OSError:
        return False
    return re.search(rb'"type"\s*:\s*"(assistant|user)"', head) is not None


def _lines(path, state, size):
    """The whole lines from state["offset"] to `size`, one at a time: a long session writes hundreds of megabytes."""
    with open(path, "rb") as f:
        f.seek(state["offset"])
        while state["offset"] < size and (raw := f.readline()).endswith(b"\n"):
            state["offset"] += len(raw)
            yield raw


def _pictured(state, found):
    if found:
        state["pictures"] = [*state.get("pictures", []), *found][-STRIP:]


def scan(path, state=None, sub=False, local=True):
    state = dict(state or {"offset": 0})
    size = os.path.getsize(path)
    if size < state["offset"]:
        state = {"offset": 0}
    for raw in _lines(path, state, size):
        at = state["offset"] - len(raw)
        if b'"tool_result"' in raw:
            if b'"type":"image"' in raw:
                _pictured(state, [{"ref": f"{at}.0", "name": ""}])
            continue
        title = b'-title"' in raw or b'"summary"' in raw
        user = b'"user"' in raw
        usage = b'"usage"' in raw and b'"assistant"' in raw
        cost = b'"cost-state"' in raw
        if not (title or user or usage or cost):
            continue
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(o, dict):
            continue
        kind = o.get("type")
        if not o.get("isSidechain") or sub:
            progress.read_line(state, o, _user_text)
            if kind == "assistant" and local:
                _pictured(state, [{"ref": f"{at}.{n}", "name": os.path.basename(p["path"])} for n, p in enumerate(pictures._all(o, ""))
                                  if p.get("path") and os.path.isfile(p["path"])])
        if kind == "custom-title" and isinstance(o.get("customTitle"), str):
            state["custom"] = o["customTitle"]
        elif kind == "ai-title" and isinstance(o.get("aiTitle"), str):
            state["ai"] = o["aiTitle"]
        elif kind == "summary" and isinstance(o.get("summary"), str):
            state["summary"] = o["summary"]
        elif kind == "cost-state" and isinstance(o.get("totalCostUSD"), (int, float)):
            state["cost"] = round(float(o["totalCostUSD"]), 4)
        elif user and not state.get("first"):
            state["first"] = first_user([raw])
            if state["first"] and not state.get("relay"):
                state["relay"] = relayed_by(raw)
        elif usage and not o.get("isSidechain"):
            message = o.get("message") if isinstance(o.get("message"), dict) else {}
            if isinstance(message.get("usage"), dict):
                state["usage"], state["model"] = message["usage"], str(message.get("model") or "")
                _count(state, str(message.get("id") or ""), message["usage"])
    return state


TOTALS = {"input_tokens": "in", "output_tokens": "out", "cache_read_input_tokens": "cache_read",
          "cache_creation_input_tokens": "cache_write"}


def _count(state, message_id, usage):
    """Tokens of the whole session. Claude writes one line per block of a message, each with the message's usage so
    far: a line of the same message replaces what its earlier lines added instead of adding again."""
    totals = dict(state.get("totals") or dict.fromkeys(TOTALS.values(), 0))
    now = {short: int(usage.get(key) or 0) for key, short in TOTALS.items()}
    before = state.get("last") if message_id and message_id == state.get("last_id") else None
    for short, value in now.items():
        totals[short] += value - (before or {}).get(short, 0)
    state["totals"], state["last"], state["last_id"] = totals, now, message_id


def title_of(state):
    found = next((state.get(k) for k in ("custom", "ai", "summary", "first") if (state.get(k) or "").strip()), "")
    return found.strip()[:TITLE]


def context(usage, model="", size=None):
    """Context used by the last assistant message, as {used, size, pct}."""
    if not isinstance(usage, dict):
        return None
    used = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    size = int(size or (1_000_000 if "1m" in str(model).lower() or used > 200_000 else 200_000))
    return {"used": used, "size": size, "pct": min(100, round(used * 100 / size))} if used else None
