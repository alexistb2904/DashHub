
import hashlib
import re
import statistics
from datetime import datetime

MAX_STEPS = 99
MAX_IDEAS = 12
LISTS = {"todowrite", "write_todos", "update_plan", "update_todo_list", "set_todo_list"}
IDEA_TOOLS = {"suggestSession", "spawn_task"}
STATES = {"completed": "done", "done": "done", "in_progress": "now", "running": "now"}
MARK = re.compile(r"^[\s>*_`-]*\[(\d{1,2})/(\d{1,2})\][\s*_`:.-]*(\S.*?)[\s*_`]*$", re.M)


def _line(value, size=160):
    return " ".join(str(value or "").split())[:size]


def stamp(text):
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0


def _move(step, status, now):
    if step["status"] == status:
        return step
    moved = {**step, "status": status}
    moved.pop("took", None)
    if status == "now":
        moved["at"] = now
    elif status == "done" and step.get("at") and now:
        moved["took"] = max(0, now - step["at"])
    return moved


def _listed(steps, rows, now):
    left, out = list(steps), []
    for row in rows[:MAX_STEPS]:
        if not isinstance(row, dict):
            continue
        text = _line(next((row[k] for k in ("content", "step", "description", "text", "title", "subject") if row.get(k)), ""))
        if not text:
            continue
        old = next((step for step in left if step["text"] == text), None)
        if old:
            left.remove(old)
        out.append(_move(old or {"text": text, "status": "next"}, STATES.get(str(row.get("status")), "next"), now))
    return out


def _begin(steps, index, now):
    return [_move(step, "done" if i < index else "now" if i == index else step["status"], now) for i, step in enumerate(steps)]


def call(plan, tool, args, now):
    plan, name = plan or {}, str(tool or "").rsplit("__", 1)[-1]
    steps = plan.get("steps", [])
    if not isinstance(args, dict):
        return plan
    if name.lower() in LISTS:
        rows = next((args[k] for k in ("todos", "items", "plan") if isinstance(args.get(k), list)), None)
        if rows is not None:
            return {**plan, "steps": _listed(steps, rows, now), "marks": False}
        done, start = args.get("done"), args.get("start")
        current = next((i for i, step in enumerate(steps) if step["status"] == "now"), None)
        if args.get("advance") and current is not None:
            done, start = [current + 1], next((i + 1 for i in range(current + 1, len(steps)) if steps[i]["status"] == "next"), None)
        done = done if isinstance(done, list) else []
        return {**plan, "steps": [_move(step, "done" if i in done else "now" if i == start else step["status"], now)
                                  for i, step in enumerate(steps, 1)]}
    if name == "TaskCreate" and args.get("subject"):
        made = plan.get("made", 0) + 1
        step = {"text": _line(args["subject"]), "status": "next", "id": str(made)}
        return {**plan, "made": made, "marks": False, "steps": [*([] if plan.get("marks") else steps), step][-MAX_STEPS:]}
    if name == "TaskUpdate":
        task, status = str(args.get("taskId")), args.get("status")
        return {**plan, "steps": [_move({**step, **({"text": _line(args["subject"])} if args.get("subject") else {})},
                                        STATES.get(str(status), "next") if status else step["status"], now) if step.get("id") == task else step
                                  for step in steps if not (step.get("id") == task and status == "deleted")]}
    return plan


def said(plan, text, now):
    plan = plan or {}
    found = [(int(m[1]), int(m[2]), _line(m[3])) for m in MARK.finditer(text)]
    found = [row for row in found if 1 <= row[0] <= row[1] <= MAX_STEPS]
    steps = plan.get("steps", [])
    if not found or (steps and not plan.get("marks") and any(step["status"] != "done" for step in steps)):
        return plan
    last, total, _ = found[-1]
    rows = {k: name for k, n, name in found if n == total}
    if not steps and found[0][0] > 1 and len(plan.get("before", ())) == total:
        steps = plan["before"]
    same = plan.get("marks") and len(steps) == total
    if len(rows) > 1:
        if same and steps[0]["status"] == "done":
            return plan
        last = 1
    if not same:
        steps = [{"text": "", "status": "next"} for _ in range(total)]
    steps = [{**step, "text": step["text"] or rows.get(i, "")} for i, step in enumerate(steps, 1)]
    return {**plan, "marks": True, "steps": _begin(steps, last - 1, now)}


def turn_ended(plan, now):
    """An agent that says "[5/5] ..." has nothing left to say once that step is over."""
    steps = (plan or {}).get("steps", [])
    return {**plan, "steps": _begin(steps, len(steps), now)} if steps and plan.get("marks") and steps[-1]["status"] == "now" else plan


def prompted(plan):
    steps = (plan or {}).get("steps", [])
    over = all(step["status"] == "done" for step in steps)
    if not steps or not (plan.get("marks") or over):
        return plan
    # An interrupted agent often goes on with "[3/5] ...". The pause is not part of the time of that step.
    before = [] if over else [{"text": step["text"], "status": "next"} if step["status"] == "now" else step for step in steps]
    return {**plan, "steps": [], "before": before}


def view(plan):
    steps = (plan or {}).get("steps")
    if not steps:
        return None
    took = [step["took"] for step in steps if step.get("took")]
    current = next((step for step in steps if step["status"] == "now"), None)
    return {"steps": [{"text": step["text"], "status": step["status"], **({"took": round(step["took"])} if step.get("took") else {})} for step in steps],
            "done": sum(step["status"] == "done" for step in steps), "n": len(steps),
            **({"since": round(current["at"])} if current and current.get("at") else {}),
            **({"pace": round(statistics.median(took))} if took else {})}


def _idea(text, prompt):
    return {"id": hashlib.md5(text.encode()).hexdigest()[:12], "text": text, "prompt": str(prompt or text)[:4000]}


def read_line(state, o, text_of):
    now = stamp(o.get("timestamp"))
    message = o.get("message") if isinstance(o.get("message"), dict) else {}
    if message.get("role") == "user":
        if text_of(o):
            state["plan"] = prompted(state.get("plan"))
        return
    for block in message.get("content") if isinstance(message.get("content"), list) else ():
        if not isinstance(block, dict):
            continue
        if block.get("type") == "tool_use":
            args = block.get("input") if isinstance(block.get("input"), dict) else {}
            state["plan"] = call(state.get("plan"), block.get("name"), args, now)
            if str(block.get("name")).rsplit("__", 1)[-1] in IDEA_TOOLS and _line(args.get("title")):
                idea = _idea(_line(args["title"], 300), args.get("prompt"))
                state["ideas"] = [*(old for old in state.get("ideas", []) if old["id"] != idea["id"]), idea][-MAX_IDEAS:]
        elif block.get("type") == "text":
            state["plan"] = said(state.get("plan"), str(block.get("text", "")), now)
    if message.get("stop_reason") == "end_turn":
        state["plan"] = turn_ended(state.get("plan"), now)
