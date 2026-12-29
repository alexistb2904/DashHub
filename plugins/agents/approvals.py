import json
import math
import re
from pathlib import Path

from dashhub.core import i18n

LOCALES = Path(__file__).parent / "locales"
SAFE_TOOLS = {"Read", "Glob", "Grep", "LS", "WebFetch", "WebSearch", "TodoWrite", "AskUserQuestion", "read_file", "list_directory", "glob",
              "grep", "search_file_content", "fs_read", "view", "ls"}
MAX_DETAIL = 100_000
ASKING = {"claude", "opencode", "qwen", "workbuddy", "zcode", "kiro"}


def risky(event):
    """Every tool but the ones that only read. MCP tools and any tool an agent adds later count as risky."""
    return event.get("tool_name") not in SAFE_TOOLS


def choices(agent, event, rules=True):
    results = {
        "allow": {"behavior": "allow"},
        "deny": {"behavior": "deny", "message": i18n.t("agents.permission_denied_from_dashhub", LOCALES)},
        "defer": None,
    }
    options = [
        {"id": "allow", "label": i18n.t("agents.allow", LOCALES)},
        {"id": "deny", "label": i18n.t("agents.deny", LOCALES)},
    ]
    destinations = {
        "session": i18n.t("agents.allow_for_this_session", LOCALES),
        "localSettings": i18n.t("agents.always_allow_here_on_this_pc", LOCALES),
        "projectSettings": i18n.t("agents.always_allow_for_this_project", LOCALES),
        "userSettings": i18n.t("agents.always_allow_for_my_account", LOCALES),
    }
    if agent == "opencode" and rules:
        options.append({"id": "always", "label": i18n.t("agents.allow_for_this_session", LOCALES)})
        results["always"] = {"behavior": "allow", "remember": "session"}
    suggestions = event.get("permission_suggestions")
    if agent in ("claude", "zcode") and rules and isinstance(suggestions, list):
        for update in suggestions[:10]:
            if not isinstance(update, dict) or update.get("type") != "addRules" or update.get("behavior") != "allow":
                continue
            destination, rules = update.get("destination"), update.get("rules")
            if not isinstance(destination, str) or destination not in destinations or not isinstance(rules, list) or not rules:
                continue
            if not all(isinstance(rule, dict) and isinstance(rule.get("toolName"), str) and
                       isinstance(rule.get("ruleContent", ""), str) for rule in rules):
                continue
            scope = ", ".join(
                f"{r['toolName']}({r['ruleContent']})" if r.get("ruleContent") else f"{r['toolName']} " + i18n.t("agents.whole_tool", LOCALES)
                for r in rules
            )
            if len(scope) > 4000:
                continue
            key = f"remember-{len(options)}"
            options.append({"id": key, "label": destinations[destination], "scope": scope})
            results[key] = {"behavior": "allow", "updatedPermissions": [update]}
    options.append({"id": "defer", "label": i18n.t("agents.answer_in_the_agent", LOCALES)})
    return options, results


APP_ACTIONS = {
    "commit": "agents.app_action_commit",
    "create_pr": "agents.app_action_create_pr",
    "merge": "agents.app_action_merge",
    "fix_ci": "agents.app_action_fix_ci",
    "address_comments": "agents.app_action_address_comments",
    "resolve_conflicts": "agents.app_action_resolve_conflicts",
    "verify": "agents.app_action_verify",
    "archive": "agents.app_action_archive",
    "new_session": "agents.app_action_new_session",
}


# Only the app itself can do these: Claude gets nothing out of them.
APP_ONLY = {"archive", "new_session"}


def end_of_turn(args):
    ask = args.get("ask") if isinstance(args, dict) else None
    if not isinstance(ask, str) or not ask.strip():
        return None
    choices, options = [], []
    for item in (args.get("actions") if isinstance(args.get("actions"), list) else [])[:4]:
        if not isinstance(item, dict):
            continue
        if item.get("action") in APP_ACTIONS:
            choices.append(i18n.t(APP_ACTIONS[item['action']], LOCALES))
        elif isinstance(item.get("label"), str) and item["label"].strip():
            choices.append(item["label"].strip()[:60])
        else:
            continue
        if item.get("action") not in APP_ONLY and all(o["label"] != choices[-1] for o in options):
            options.append({"label": choices[-1], "description": str(item.get("line") or "")[:500]})
    return {"text": ask.strip()[:200], "choices": choices, "options": options}


def kind_of(agent, event):
    tool, args = event.get("tool_name"), event.get("tool_input")
    if not isinstance(args, dict):
        return None
    if tool == "AskUserQuestion" and agent in ASKING and questions(event):
        return "question"
    if tool == "ExitPlanMode" and agent == "claude" and isinstance(args.get("plan"), str):
        return "plan"
    return None


def questions(event):
    found = []
    raw = (event.get("tool_input") or {}).get("questions")
    for q in raw[:4] if isinstance(raw, list) else ():
        if not isinstance(q, dict) or not isinstance(q.get("question"), str) or not q["question"].strip():
            continue
        options = [{"label": o["label"][:200], "description": str(o.get("description") or "")[:500]}
                   for o in q.get("options") or [] if isinstance(o, dict) and isinstance(o.get("label"), str)][:8]
        found.append({"question": q["question"][:1000], "header": str(q.get("header") or "")[:40], "options": options,
                      "multiSelect": bool(q.get("multiSelect"))})
    return found


MAX_QUESTIONS = 8
MAX_OPTIONS = 20
MULTIPLE = ("multiSelect", "multi_select", "is_multi_select", "isMultiSelect", "allow_multiple", "allowMultiple", "multiple")


def _first(item, *names):
    return next((item[n].strip() for n in names if isinstance(item.get(n), str) and item[n].strip()), "")


def _listed(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    return value if isinstance(value, list) else []


def _questionnaire(text):
    """The text form of Droid: [question], [topic] and [option] lines."""
    found = []
    for kind, value in re.findall(r"\[(question|topic|option)\][ \t]*(.+)", text):
        if kind == "question":
            found.append({"question": value, "options": []})
        elif found and kind == "topic":
            found[-1]["header"] = value
        elif found:
            found[-1]["options"].append(value)
    return found


def asked(args):
    """The questions of any agent in the shape of AskUserQuestion. Empty when one can't be shown whole: half a form is no answer."""
    if not isinstance(args, dict):
        return []
    if isinstance(args.get("requestedSchema"), dict):
        return [field["question"] for field in form(args["requestedSchema"], _first(args, "message", "question"))]
    text = args.get("questionnaire")
    raw = _questionnaire(text) if isinstance(text, str) else _listed(args.get("questions")) or [args]
    found = []
    for q in raw:
        q = {"question": q} if isinstance(q, str) else q
        if not isinstance(q, dict):
            return []
        options = []
        for o in _listed(q.get("options")) or _listed(q.get("choices")):
            o = {"label": o} if isinstance(o, str) else o if isinstance(o, dict) else {}
            label = _first(o, "label", "title", "text", "name", "value")[:200]
            if not label:
                return []
            if all(label != known["label"] for known in options):
                options.append({"label": label, "description": _first(o, "description")[:500]})
        found.append({"question": _first(q, "question", "prompt", "title", "text", "message")[:1000], "header": _first(q, "header")[:40],
                      "options": options, "multiSelect": any(q.get(k) in (True, "true") for k in MULTIPLE)})
    names = [q["question"] for q in found]
    if not all(names) or len(set(names)) < len(names) or len(found) > MAX_QUESTIONS or any(len(q["options"]) > MAX_OPTIONS for q in found):
        return []
    return found


def form(schema, message=""):
    """The fields of an MCP form as questions. Optional fields are left out when others are required. Empty when a field has no
    simple answer: the form then stays on the PC."""
    props = schema.get("properties")
    props = props if isinstance(props, dict) else {}
    required = schema.get("required") if isinstance(schema.get("required"), list) else []
    names = [n for n in props if n in required] or list(props)
    if not names or len(names) > MAX_QUESTIONS:
        return []
    fields = []
    for name in names:
        spec = props[name] if isinstance(props[name], dict) else {}
        kind, multi = spec.get("type"), spec.get("type") == "array"
        source = spec.get("items") if multi else spec
        source = source if isinstance(source, dict) else {}
        listed = source.get("oneOf") or source.get("anyOf")
        if isinstance(source.get("enum"), list):
            labels = source.get("enumNames") if isinstance(source.get("enumNames"), list) else source["enum"]
            values = dict(zip(map(str, labels), source["enum"]))
        elif isinstance(listed, list) and all(isinstance(o, dict) and "const" in o for o in listed):
            values = {str(o.get("title") or o["const"]): o["const"] for o in listed}
        elif kind == "boolean":
            values = {i18n.t("agents.yes", LOCALES): True, i18n.t("agents.no", LOCALES): False}
        elif kind in ("string", "number", "integer"):
            values = {}
        else:
            return []
        if len(values) > MAX_OPTIONS or any(not label or len(label) > 200 for label in values):
            return []
        title = _first(spec, "title") or str(name)
        about = _first(spec, "description")
        text = title + (f": {about}" if about else "")
        if message and not fields:
            text = message if len(names) == 1 else f"{message}\n{text}"
        fields.append({"name": name, "type": kind, "values": values, "spec": spec,
                       "question": {"question": text[:1000], "header": title[:40] if len(names) == 1 else "",
                                    "options": [{"label": label, "description": ""} for label in values], "multiSelect": multi}})
    return fields if len({f["question"]["question"] for f in fields}) == len(fields) else []


def form_content(fields, answers):
    content = {}
    for f in fields:
        given = answers[f["question"]["question"]]
        labels, other = given.get("labels") or [], (given.get("other") or "").strip()
        if f["values"]:
            if other:
                raise ValueError()
            picked = [f["values"][label] for label in labels]
            content[f["name"]] = picked if f["type"] == "array" else picked[0]
        else:
            content[f["name"]] = int(other) if f["type"] == "integer" else float(other) if f["type"] == "number" else other
            size = len(other) if f["type"] == "string" else content[f["name"]]
            low, high = ("minLength", "maxLength") if f["type"] == "string" else ("minimum", "maximum")
            if not math.isfinite(size) or size < f["spec"].get(low, size) or size > f["spec"].get(high, size):
                raise ValueError()
    return content


def answered(decision):
    """What the model reads in place of the question."""
    if decision["behavior"] != "allow":
        return ("This is not an error. The user saw this question in DashHub and chose not to answer it. Don't ask it again. "
                "Go on with your best judgment, or stop and say what you need.")
    lines = "\n".join(f"- {question}\n  Answer: {text}" for question, text in decision["updatedInput"]["answers"].items())
    return ("This is not an error. The user already answered this question in DashHub, so the tool did not have to run:\n"
            f"{lines}\nTake this as the result of the tool and go on. Don't ask again.")


def question_choices():
    options = [{"id": "dismiss", "label": i18n.t("agents.dont_answer", LOCALES)},
               {"id": "defer", "label": i18n.t("agents.answer_in_the_agent", LOCALES)}]
    return options, {"dismiss": {"behavior": "deny"}, "defer": None}


def _quoted(label):
    return json.dumps(label, ensure_ascii=False) if ", " in label or '"' in label else label


def answer(agent, event, asked, answers):
    if not isinstance(answers, dict):
        raise ValueError()
    joined, lists = {}, []
    for q in asked:
        given = answers.get(q["question"])
        if not isinstance(given, dict):
            raise ValueError()
        labels, other = given.get("labels") or [], given.get("other") or ""
        valid = {o["label"] for o in q["options"]}
        if not isinstance(labels, list) or not isinstance(other, str) or not all(isinstance(x, str) and x in valid for x in labels):
            raise ValueError()
        other = other.strip()[:2000]
        labels = list(dict.fromkeys(labels))
        picked = labels + ([other] if other else [])
        if not picked or (not q["multiSelect"] and len(picked) > 1):
            raise ValueError()
        joined[q["question"]] = ", ".join([_quoted(x) for x in labels] + ([other] if other else []))
        lists.append(picked)
    decision = {"behavior": "allow", "updatedInput": {**event["tool_input"], "answers": joined}}
    return {**decision, "lists": lists} if agent == "opencode" else decision


def codex_question(arguments):
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except ValueError:
            return None
    found = arguments.get("questions") if isinstance(arguments, dict) else None
    first = found[0] if isinstance(found, list) and found and isinstance(found[0], dict) else None
    text = first.get("question") if first else None
    if not isinstance(text, str) or not text.strip():
        return None
    choices = [o["label"].strip()[:60] for o in first.get("options") or [] if isinstance(o, dict) and isinstance(o.get("label"), str)][:4]
    return {"text": text.strip()[:200], "choices": choices}


def plan_choices(event):
    suggestions = event.get("permission_suggestions")
    suggestions = suggestions if isinstance(suggestions, list) else []

    def mode(name):
        offered = next((s for s in suggestions if isinstance(s, dict) and s.get("type") == "setMode" and s.get("mode") == name), None)
        return offered or {"type": "setMode", "mode": name, "destination": "session"}

    options = [
        {"id": "accept", "label": i18n.t("agents.approve_and_accept_edits", LOCALES)},
        {"id": "default", "label": i18n.t("agents.approve_and_review_each_edit", LOCALES)},
        {"id": "deny", "label": i18n.t("agents.deny", LOCALES)},
        {"id": "changes", "label": i18n.t("agents.ask_for_changes", LOCALES)},
        {"id": "defer", "label": i18n.t("agents.answer_in_the_agent", LOCALES)},
    ]
    return options, {
        "accept": {"behavior": "allow", "updatedPermissions": [mode("acceptEdits")]},
        "default": {"behavior": "allow", "updatedPermissions": [mode("default")]},
        "deny": {"behavior": "deny"},
        "changes": {"behavior": "deny"},
        "defer": None,
    }


def describe(agent, event):
    tool, args = event.get("tool_name"), event.get("tool_input")
    if not isinstance(tool, str) or not tool or not isinstance(args, dict):
        return None
    if agent == "claude" and tool in {"AskUserQuestion", "ExitPlanMode"}:
        return None
    detail = json.dumps(args, ensure_ascii=False, indent=2)
    if len(detail) > MAX_DETAIL:
        return None
    return tool, detail
