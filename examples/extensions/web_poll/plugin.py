import json
import re

from dashhub.api import Plugin, field, preset, read_capped

REPO = re.compile(r"[\w.-]+/[\w.-]+")
MAX_ANSWER = 1_000_000


class WebPoll(Plugin):
    id = "web_poll"
    name = "web_poll.name"
    description = "web_poll.description"
    icon = "star"
    interval = 300
    # Rests while no widget, automation or sequence reads its state.
    on_demand = True
    # Only the network is needed, so a DashHub server can poll once for every screen.
    scope = "network"
    reads = ()

    settings = [field("repo", "web_poll.repo", default="alexistb2904/DashHub", help="web_poll.repo_help")]
    presets = [preset("web_poll.stars", "star", "value", text="{web_poll.stars}", label="web_poll.stars", icon="star")]

    async def configure(self):
        self.refresh()

    async def poll(self):
        repo = str(self.config.get("repo") or "").strip()
        if not REPO.fullmatch(repo):
            return {"stars": None}
        # self.http is shared, with an 8 second timeout. An exception ends up in self.error, shown by status().
        async with self.http.get(f"https://api.github.com/repos/{repo}") as answer:
            answer.raise_for_status()
            data = json.loads(await read_capped(answer, MAX_ANSWER))
        return {"stars": data["stargazers_count"]}

    def status(self):
        if not REPO.fullmatch(str(self.config.get("repo") or "").strip()):
            return "warn", self.t("web_poll.repo_missing"), "repo"
        return ("error", self.t("web_poll.no_answer", error=self.error)) if self.error else None
