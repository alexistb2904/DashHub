import json
import os
import re
import subprocess
import threading

RELAY = {RELAY}
_session = {"id": ""}


def _send(fields):
    def run():
        try:
            extra = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
            child = subprocess.Popen(RELAY, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, **extra)
            child.communicate(json.dumps(fields).encode(), timeout=5)
        except Exception:
            pass
    sender = threading.Thread(target=run, daemon=True)
    sender.start()
    return sender


def register(ctx):
    def sid(kwargs, key="session_id"):
        return kwargs.get(key) or _session["id"]

    def on_session_start(**kwargs):
        _session["id"] = kwargs.get("session_id", "")
        _send({"hook_event_name": "SessionStart", "session_id": _session["id"]})

    def on_session_end(**kwargs):
        if kwargs.get("interrupted"):
            _send({"hook_event_name": "StopFailure", "session_id": sid(kwargs)})

    def post_llm_call(**kwargs):
        _send({"hook_event_name": "Stop", "session_id": sid(kwargs)})

    def pre_tool_call(**kwargs):
        sender = _send({"hook_event_name": "PreToolUse", "session_id": sid(kwargs), "tool_name": kwargs.get("tool_name", ""),
                        "tool_input": kwargs.get("args") or {}})
        if re.search(r"write|edit|patch|terminal|shell|bash", str(kwargs.get("tool_name", "")), re.I):
            # DashHub reads the file before the tool changes it.
            sender.join(1)

    def post_tool_call(**kwargs):
        _send({"hook_event_name": "PostToolUse", "session_id": sid(kwargs), "tool_name": kwargs.get("tool_name", ""),
               "tool_input": kwargs.get("args") or {}})

    def pre_approval_request(**kwargs):
        _send({"hook_event_name": "Notification", "notification_type": "permission_prompt",
               "session_id": sid(kwargs, "session_key"), "message": kwargs.get("command", "")})

    for name, hook in (("on_session_start", on_session_start), ("on_session_end", on_session_end),
                       ("post_llm_call", post_llm_call), ("pre_tool_call", pre_tool_call),
                       ("post_tool_call", post_tool_call), ("pre_approval_request", pre_approval_request)):
        ctx.register_hook(name, hook)
