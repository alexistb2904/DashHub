import json
import os
import re
import time

from . import conversation

RUN = re.compile(r"wf_[\w-]{1,40}$")
MAX_RUNS = 5
MAX_AGENTS = 60
LOST = 900
ENDED = {"completed": "done", "killed": "stopped"}
# The rest of a report is every prompt and result of the run, often hundreds of kB.
KEPT = ("status", "workflowName", "summary", "error", "phases", "startTime", "durationMs", "totalTokens")
TEXT = r"\s*:\s*(['\"`])((?:\\.|(?!\1).)*)\1"


def _line(value, size=160):
    if isinstance(value, dict):
        value = value.get("summary")
    if not isinstance(value, str):
        return ""
    return next((text for line in value.splitlines() if (text := line.strip().lstrip("#").strip())), "")[:size]


def _mtime(path):
    try:
        return os.stat(path).st_mtime
    except OSError:
        return 0


def _json(path):
    try:
        with open(path, encoding="utf-8") as f:
            found = json.load(f)
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def meta(script):
    """The name, description and phase titles a script declares. Its meta block is a plain literal by contract."""
    start = script.find("export const meta")
    if start < 0:
        return {}
    first = script[start:].split("\n", 1)[0].rstrip(" ;\r")
    block = first if first.endswith("}") else script[start:].split("\n}", 1)[0]
    clean = lambda text: re.sub(r"\\(.)", r"\1", text)
    found = {key: clean(m[2]) for key in ("name", "description") if (m := re.search(rf"\b{key}{TEXT}", block))}
    return {**found, "phases": [clean(m[2])[:80] for m in re.finditer(rf"\btitle{TEXT}", block)][:20]}


def _script(folder, run, launch, began):
    """`launch` is the last (time, script or path) the session gave to the Workflow tool, for a run without its own copy."""
    try:
        path = next((e.path for e in os.scandir(os.path.join(folder, "workflows", "scripts")) if e.name.endswith(f"{run}.js")), None)
    except OSError:
        path = None
    if not path and launch and began >= launch[0] - 5:
        if "export const meta" in launch[1]:
            return meta(launch[1])
        path = launch[1] if launch[1].endswith(".js") else None
    try:
        with open(path or "", encoding="utf-8") as f:
            return meta(f.read(16384))
    except (OSError, ValueError):
        return {}


def _journal(path):
    agents = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                aid = row.get("agentId") if isinstance(row, dict) else None
                if not isinstance(aid, str) or not re.fullmatch(r"[\w-]{1,80}", aid):
                    continue
                if row.get("type") == "started":
                    agents[aid] = {"name": str(row.get("label") or "")[:120], "phase": str(row.get("phase") or "")[:80],
                                   "status": "working", "detail": ""}
                elif row.get("type") == "result" and aid in agents:
                    agents[aid].update(status="done", detail=_line(row.get("result")))
    except OSError:
        pass
    return agents


def _run(folder, root, run, cache, launch, resumed):
    here = os.path.join(root, run)
    journal, report = os.path.join(here, "journal.jsonl"), os.path.join(folder, "workflows", f"{run}.json")
    written, ended = _mtime(journal), _mtime(report)
    old = cache.setdefault(run, {"files": {}})
    if old.get("key") != (written, ended):
        final = _json(report) if ended else {}
        old.update(key=(written, ended), agents=_journal(journal), final=final and {key: final.get(key) for key in KEPT})
        for agent in old["agents"].values():
            agent.update(type="", since=round(written))
        for row in final.get("workflowProgress") or []:
            agent = old["agents"].get(row.get("agentId")) if isinstance(row, dict) else None
            if agent and row.get("state") != "done":
                agent["status"] = "error" if row.get("state") in ("error", "failed") else "stopped"
    for aid in old["agents"].keys() - old["files"].keys():
        path = os.path.join(here, f"agent-{aid}.jsonl")
        sidecar = path[:-6] + ".meta.json"
        if began := _mtime(sidecar):
            old["files"][aid] = {"type": str(_json(sidecar).get("agentType") or "")[:60], "since": round(began), "path": path}
    if "script" not in old:
        began = min([f["since"] for f in old["files"].values()] or [_mtime(here)])
        old.update(script=_script(folder, run, launch, began), since=round(began))
    final, script, files = old["final"], old["script"], old["files"]
    agents, paths = {}, {}
    for aid, agent in old["agents"].items():
        file = files.get(aid)
        agents[aid] = dict(agent)
        if file:
            file["conv"] = file.get("conv") or conversation.readable(file["path"])
            agents[aid].update(type=file["type"], since=file["since"], conv=file["conv"])
            if file["conv"]:
                paths[aid] = file["path"]
    if final:
        status = ENDED.get(final.get("status"), "error")
    else:
        busy = [files[aid]["path"] for aid, a in agents.items() if a["status"] == "working" and aid in files]
        alive = max([written, _mtime(here), *map(_mtime, busy)])
        # A closed terminal leaves no report: a run whose files stay still is not shown as working forever.
        status = "working" if time.time() - alive < LOST and alive >= resumed else "unknown"
    if status != "working":
        for agent in agents.values():
            if agent["status"] == "working":
                agent["status"] = "stopped" if final else "unknown"
    titles = [str(p["title"])[:80] for p in final.get("phases") or [] if isinstance(p, dict) and p.get("title")] or script.get("phases", [])
    titles = list(dict.fromkeys([*titles, *(a["phase"] for a in agents.values())]))
    phases = [{"title": title, "n": sum(a["phase"] == title for a in agents.values()),
               "done": sum(a["phase"] == title and a["status"] == "done" for a in agents.values())} for title in titles]
    total, done = len(agents), sum(a["status"] == "done" for a in agents.values())
    kept = set(sorted(agents, key=lambda aid: (agents[aid]["status"] != "working", -agents[aid]["since"]))[:MAX_AGENTS])
    number = lambda key: final[key] if isinstance(final.get(key), (int, float)) else 0
    return {
        "id": run, "name": str(final.get("workflowName") or script.get("name") or "")[:120],
        "description": str(final.get("summary") or script.get("description") or "")[:300],
        "status": status, "since": round(number("startTime") / 1000) or old["since"], "took": round(number("durationMs") / 1000),
        "tokens": number("totalTokens"), "error": _line(final.get("error")) if status == "error" else "",
        "phases": phases, "n": total, "done": done, "agents": {aid: agents[aid] for aid in agents if aid in kept},
    }, paths, set(agents)


def read(transcript, cache, launch=None, resumed=0):
    """The latest workflow runs of a Claude Code session, newest first, the transcript of each of their agents and the ids
    of all of them. A run does not outlive its process, so one last written before the session was `resumed` is over."""
    folder = transcript[:-6]
    root = os.path.join(folder, "subagents", "workflows")
    try:
        runs = sorted((e for e in os.scandir(root) if RUN.match(e.name) and e.is_dir()), key=lambda e: -_mtime(e.path))[:MAX_RUNS]
    except OSError:
        return [], {}, set()
    found, paths, ids = [], {}, set()
    for entry in runs:
        run, files, agents = _run(folder, root, entry.name, cache, launch, resumed)
        found.append(run)
        paths.update(files)
        ids |= agents
    return sorted(found, key=lambda run: -run["since"]), paths, ids
