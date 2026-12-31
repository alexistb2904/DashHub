import asyncio
import contextvars
import json
import time

from ..displays import devices
from ..core import i18n, logic
from ..platform import overlay
from ..dashboard import themes
from ..api import Plugin, action, button, field
from ..core.logic import complete, convert, render, test_all

OP_LABELS = [["true", "core.is_true"], ["false", "core.is_false"], ["==", "core.equals"], ["!=", "core.is_not_equal_to"],
             [">", "core.is_greater_than"], ["<", "core.is_less_than"], [">=", "core.is_at_least"], ["<=", "core.is_at_most"],
             ["contains", "core.contains"]]
# shortcut: a Repeat until gives up after an hour, because the button that started it waits for it. Raise it if someone needs longer inside a sequence.
LONGEST = 3600
# What the last rounds of a Repeat ask of the screen that started it.
MOST_ANSWERS = 100
ON_SCREENS = field("screens", "core.which_screens", kind="remote", url="/api/admin/screens?all=1", multi=True, help="core.empty_means_the_screen_pressed")


class Flow(Plugin):
    id = "flow"
    name = "core.flow"
    icon = "branch"
    description = "core.conditions_delays_loops_variables_and_page"
    presets = [
        button("core.next_page", "chevron-right", "flow.page", page="next"),
        button("core.previous_page", "chevron-left", "flow.page", page="prev"),
        button("core.go_to_page", "layers", "flow.page", page=""),
        button("core.switch_profile", "layers", "flow.profile_on", profile=""),
        button("core.run_a_sequence", "play", "flow.call", sequence=""),
    ]

    def __init__(self, host, folder):
        super().__init__(host, folder)
        self.jobs = set()

    @action("if", "core.if_else", icon="branch", fields=[
        field("branches", "core.if_else_if", kind="branches", choices=OP_LABELS,
              default=[{"join": "and", "conds": [], "then": []}]),
        field("else", "core.else", kind="actions"),
    ])
    async def if_(self, branches=None, path="", op="true", value=None, then=None, **rest):
        if branches is None:
            branches = [{"conds": [{"path": path, "op": op, "value": value}], "then": then}]
        state = self.host.state
        chosen = next((b.get("then") for b in branches if isinstance(b, dict) and test_all(state, b.get("conds"), b.get("join"))),
                      rest.get("else"))
        return await self.host.run(chosen or [])

    if_._dh["legacy"] = ["path", "op", "value", "then"]

    @action("repeat", "core.repeat", icon="repeat", fields=[
        field("times", "core.number_of_times", kind="number", default=2),
        field("until", "core.repeat_until", kind="condition"),
        field("actions", "core.actions", kind="actions"),
    ])
    async def repeat(self, times=2, until=None, actions=None):
        until = until if isinstance(until, dict) and until.get("conds") else None
        if until:
            if not complete(until["conds"]):
                raise ValueError(i18n.t("core.choose_what_ends_this_loop"))
            loops, key, mine = self.host.automations.loops, json.dumps([until, actions], sort_keys=True, default=str), object()
            # Starting the same loop again ends it, as doing its trigger again does for an automation.
            if loops.pop(key, None):
                return None
            loops[key] = mine
        out, done, begun = {"client": [], "errors": []}, 0, time.time()
        token = logic.running.set({**logic.running.get(), "loop": lambda: {"times": done, "seconds": int(time.time() - begun)}})
        most = min(max(int(float(times or 1)), 1), 50)
        try:
            while True:
                result = await self.host.run(actions or [])
                if until and devices.unattended.get():
                    self.host.publish("client", result["client"])
                else:
                    out["client"] = [*out["client"], *result["client"]][-MOST_ANSWERS:]
                out["errors"] += result["errors"]
                done += 1
                if not until:
                    if done >= most:
                        return out
                    continue
                ended = loops.get(key) is not mine or logic.stopping.get()() or self.host.automations.closing
                if ended or result["errors"] or test_all(self.host.state, until["conds"], until.get("join")) or time.time() - begun > LONGEST:
                    return out
                await asyncio.sleep(0.05)
                self.host.refill()
        finally:
            logic.running.reset(token)
            if until and loops.get(key) is mine:
                del loops[key]

    @action("set", "core.set_a_variable", icon="variable", fields=[
        field("name", "core.variable"),
        field("op", "core.operation", kind="select", default="set",
              choices=[["set", "core.set_to_value"], ["toggle", "core.toggle_true_or_false"], ["add", "core.add"]]),
        field("value", "core.value", help="core.not_needed_for_toggle_use_a"),
    ])
    def set_(self, name="", op="set", value=""):
        name = str(name).strip()
        if not name:
            raise ValueError(i18n.t("core.missing_variable_name"))
        current = self.host.state["vars"].get(name)
        if op == "toggle":
            new = not current
        elif op == "add":
            step = convert(value if value not in (None, "") else "1")
            if isinstance(step, bool) or not isinstance(step, (int, float)):
                raise ValueError(i18n.t("core.the_value_to_add_must_be"))
            new = (current if isinstance(current, (int, float)) and not isinstance(current, bool) else 0) + step
        else:
            new = convert(render(value, self.host.state)) if isinstance(value, str) else convert(value)
        self.host.set_var(name, new)

    @action("append", "core.add_to_a_list", icon="chart", fields=[
        field("name", "core.variable", help="core.add_to_a_list_help"),
        field("by", "core.one_entry_per", kind="select", default="time",
              choices=[["time", "core.entry_per_run"], ["day", "core.entry_per_day"], ["name", "core.entry_per_name"]]),
        field("label", "core.entry_name", when="by=name", help="core.use_a_value_in_braces"),
        field("value", "core.value", default="1", help="core.entry_value_help"),
        field("keep", "core.entries_kept", kind="number", default=100),
    ])
    def append(self, name="", by="time", label="", value="1", keep=100):
        name, state = str(name).strip(), self.host.state
        if not name:
            raise ValueError(i18n.t("core.missing_variable_name"))
        value = convert(render(value, state)) if isinstance(value, str) else convert(value)
        rows = [r for r in state["vars"].get(name) or [] if isinstance(r, dict)] if isinstance(state["vars"].get(name), list) else []
        if by in ("day", "name"):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(i18n.t("core.the_value_to_add_must_be"))
            key = time.strftime("%Y-%m-%d") if by == "day" else render(str(label), state).strip()[:80]
            if not key:
                raise ValueError(i18n.t("core.missing_entry_name"))
            old = next((r for r in rows if r.get(by) == key), None)
            before = old.get("value") if old else 0
            total = round((before if isinstance(before, (int, float)) else 0) + value, 6)
            # The entry moves to the end, so the ones that go first are those nothing was added to for the longest.
            rows = [*(r for r in rows if r is not old), {by: key, "value": total}]
        else:
            rows = [*rows, {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "value": value[:200] if isinstance(value, str) else value}]
        self.host.set_var(name, rows[-min(max(int(float(keep or 100)), 1), 500):])

    @action("delay", "core.wait", icon="clock", fields=[field("ms", "core.duration_in_milliseconds", kind="number", default=500)])
    async def delay(self, ms=500):
        await asyncio.sleep(min(max(float(ms), 0), 10000) / 1000)

    @action("notify", "core.show_a_notification_on_the_hub", icon="bell", fields=[
        field("title", "core.title", default=""),
        field("body", "core.message", kind="textarea", help="core.use_a_value_in_braces"),
        field("screens", "core.which_screens", kind="remote", url="/api/admin/screens", multi=True, help="core.empty_means_every_screen"),
    ])
    def notify(self, title="", body="", screens=None):
        state = self.host.state
        ips = [s.get("value") if isinstance(s, dict) else s for s in screens or []]
        self.host.notify("DashHub", render(title, state) or "DashHub", render(body, state), ips=ips or None)

    @action("pc_notify", "core.show_a_notification_on_the_pc", icon="monitor", fields=[
        field("title", "core.title", default=""),
        field("body", "core.message", kind="textarea", help="core.use_a_value_in_braces"),
        field("buttons", "core.buttons", kind="buttons", help="core.pc_notify_buttons_help"),
        field("timeout", "core.answer_within_seconds", kind="number", default=60),
    ])
    async def pc_notify(self, title="", body="", buttons=None, timeout=60):
        state = self.host.state
        title, body = render(title, state) or "DashHub", render(body, state)
        choices = [b for b in buttons or [] if isinstance(b, dict) and str(b.get("label") or "").strip()][:3]
        if not choices:
            return await overlay.notify(title, body)
        labels = [render(str(b["label"]).strip(), state)[:40] for b in choices]
        # The chosen button's actions run as if they followed this one in its list: same screen, same rights.
        context = contextvars.copy_context()

        def chosen(index):
            self.host.set_state("flow", {**(self.host.state.get("flow") or {}), "answer": labels[index], "question": title, "at": time.time()})
            job = asyncio.get_running_loop().create_task(self._answer(choices[index].get("actions") or []), context=context)
            self.jobs.add(job)
            job.add_done_callback(self.jobs.discard)

        try:
            seconds = min(max(float(timeout), 5), 600)
        except (TypeError, ValueError):
            seconds = 60
        await overlay.notify(title, body, labels, chosen, seconds, self.host.settings["port"] if self.host.managed else None)

    async def _answer(self, actions):
        for error in (await self.host.run(actions))["errors"]:
            print(f"Notification button: {error}", flush=True)

    @action("desktop_message", "core.show_a_message_on_the_desktop", icon="window", fields=[
        field("title", "core.title", default=""),
        field("body", "core.message", kind="textarea", help="core.use_a_value_in_braces"),
        field("position", "core.where_on_the_desktop", kind="select", default="top-right",
              choices=[[key, f"core.spot_{key.replace('-', '_')}"] for key in overlay.SPOTS]),
        field("seconds", "core.shown_for_seconds", kind="number", default=5),
    ])
    def desktop_message(self, title="", body="", position="top-right", seconds=5):
        if not self.host.managed:
            raise RuntimeError(i18n.t("core.needs_the_dashhub_app"))
        state = self.host.state
        overlay.show(self.host.settings["port"], render(title, state), render(body, state), position, seconds)

    @action("desktop_widget", "core.desktop_widget", icon="monitor", keywords=["overlay", "front", "game", "position", "show", "hide", "click"], fields=[
        field("widget", "core.desktop_widget_which", kind="desktop_widget"),
        field("op", "core.operation", kind="select", default="show",
              choices=[["show", "core.desktop_widget_show"], ["hide", "core.desktop_widget_hide"], ["toggle", "core.desktop_widget_toggle"],
                       ["click", "core.desktop_widget_click"], ["through", "core.desktop_widget_through"], ["back", "core.desktop_widget_back"]]),
        field("layer", "core.desktop_widget_layer", kind="select", default="", when="op=show|toggle",
              choices=[["", "core.desktop_widget_as_set"], ["front", "core.desktop_widget_front"], ["behind", "core.desktop_widget_behind"]]),
        field("x", "core.desktop_widget_x", kind="number", when="op=show|toggle"),
        field("y", "core.desktop_widget_y", kind="number", when="op=show|toggle", help="core.desktop_widget_spot_help"),
    ])
    def desktop_widget(self, widget="", op="show", layer="", x=None, y=None):
        if not self.host.desktop:
            raise RuntimeError(i18n.t("core.needs_the_dashhub_app"))
        if not self.host.desktop.move(widget, op, layer, x, y):
            raise ValueError(i18n.t("core.desktop_widget_gone"))

    def _on_screens(self, order, screens):
        """Without a choice, the screen that was pressed obeys the answer. An automation has none, so every screen gets it."""
        chosen = {str(s.get("value") if isinstance(s, dict) else s) for s in screens or []}
        everyone = "all" in chosen or not chosen and devices.unattended.get()
        if not chosen and not everyone:
            return {"client": [order]}
        reached = self.host.order(order, None if everyone else chosen)
        if chosen and not reached:
            raise RuntimeError(i18n.t("core.screen_not_connected"))
        if order["do"] == "flow.profile" and reached and all(q.locked for q in reached):
            raise RuntimeError(i18n.t("core.screen_keeps_its_profile"))

    @action("page", "core.go_to_page", icon="layers", fields=[field("page", "core.page", kind="page"), ON_SCREENS])
    def page(self, page=None, screens=None):
        return self._on_screens({"do": "flow.page", "page": page}, screens)

    @action("next_page", "core.next_page", icon="chevron-right", fields=[ON_SCREENS])
    def next_page(self, screens=None):
        return self.page("next", screens)

    @action("prev_page", "core.previous_page", icon="chevron-left", fields=[ON_SCREENS])
    def prev_page(self, screens=None):
        return self.page("prev", screens)

    @action("profile_on", "core.switch_profile", icon="layers", keywords=["turn on", "activate"], fields=[
        field("profile", "core.profile", kind="remote", url="/api/admin/profiles"), ON_SCREENS,
    ])
    def profile_on(self, profile="", screens=None):
        return self._on_screens({"do": "flow.profile", "profile": profile, "on": True}, screens)

    @action("profile_off", "core.turn_off_a_profile", icon="layers", fields=[
        field("profile", "core.profile", kind="remote", url="/api/admin/profiles", help="core.turn_off_a_profile_help"), ON_SCREENS,
    ])
    def profile_off(self, profile="", screens=None):
        return self._on_screens({"do": "flow.profile", "profile": profile, "on": False}, screens)

    # Kept in the state, not sent once: a screen that reconnects during a game still wears the game's theme.
    @action("theme", "core.switch_theme", icon="palette", fields=[
        field("theme", "core.theme", kind="remote", url="/api/admin/theme-choices"),
    ])
    def theme(self, theme=""):
        look = None if theme in ("", "usual") else themes.find(self.host.deck, theme)
        if theme not in ("", "usual") and not look:
            raise ValueError(i18n.t("core.this_theme_no_longer_exists"))
        self.publish(look, "theme")

    @action("call", "core.run_a_sequence", icon="play", fields=[
        field("sequence", "core.sequence", kind="remote", url="/api/admin/sequences"),
    ])
    async def call(self, sequence=""):
        found = next((s for s in self.host.deck_for(devices.acting.get()).get("sequences", []) if s["id"] == sequence), None)
        if not found:
            raise ValueError(i18n.t("core.this_sequence_no_longer_exists"))
        return await self.host.run(found["actions"])

    # Starts it as its own trigger would, without waiting: its Only if and cooldown apply, and an automation that is already running is left alone, so two automations starting each other can't loop.
    @action("automation", "core.run_an_automation", icon="bolt", fields=[
        field("automation", "core.automation", kind="remote", url="/api/admin/automation-choices"),
    ])
    def automation(self, automation=""):
        autos = getattr(self.host, "automations", None)
        found = autos and autos.find(automation)
        if not found:
            raise ValueError(i18n.t("core.this_automation_no_longer_exists"))
        autos.launch(found)

    @action("stop_automation", "core.stop_an_automation", icon="stop", fields=[
        field("automation", "core.automation", kind="remote", url="/api/admin/automation-choices", help="core.empty_stops_every_automation"),
    ])
    def stop_automation(self, automation=""):
        if autos := getattr(self.host, "automations", None):
            autos.halt(automation)
