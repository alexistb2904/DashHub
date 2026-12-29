"""DashHub plugin template.

Copy this folder, rename it and start editing:

    cp -r plugins/_template plugins/my_plugin

Then replace every "template" with your plugin id: the `id` below, the type in `widgets`,
the action paths, the keys in locales/*.json and the names in widget.js and widget.css.
Folders whose name starts with "_" are never loaded, so this template stays out of the app
until you copy it. The full guide is docs/extensions/first-extension.md.
"""

from aiohttp import web

from dashhub.api import Plugin, action, control, field, slider


class Template(Plugin):
    # The id prefixes everything the plugin exposes: actions ("template.add"),
    # state ("template.count") and translation keys ("template.name").
    id = "template"

    # Text shown by the editor. Every text is a translation key from locales/<language>.json.
    name = "template.name"
    description = "template.description"
    icon = "puzzle"

    # poll() runs every `interval` seconds while at least one screen is connected.
    # Set it to None if the plugin has nothing to poll. Set `always = True` to poll with no screen.
    interval = 5

    # poll() rests while no widget, automation or sequence uses the plugin. Leave this out if it must watch for events by itself.
    on_demand = True

    # The plugins whose state this one reads, such as ("media",). Left out, an installed plugin can keep all the others polling.
    reads = ()

    # "local" (default) needs this machine. Use "network" if only the network is needed, so a server can run it once for every screen.
    # scope = "network"

    # Settings shown under Editor > Extensions. Values arrive in self.config, saved between runs.
    # quick=True also shows the field in the settings of this plugin's widgets.
    settings = [
        field("step", "template.step", kind="number", default=1, quick=True, help="template.step_help"),
        field("label", "template.label", default="", help="template.label_help"),
    ]

    # Widgets drawn by widget.js. w and h count half buttons: w=2, h=2 is one button.
    # Their fields appear in the editor when the widget is selected, and arrive in the widget as w.<key>.
    # may lists the actions widget.js calls with run(). The server refuses any other.
    widgets = [
        dict(type="template.counter", may=["template.add", "template.reset"], label="template.counter", icon="puzzle", w=4, h=2, fields=[
            field("big", "template.big_number", kind="bool", default=True),
        ]),
    ]

    # Ready-made items for the editor's library, next to the buttons generated from `short=` below.
    presets = [
        slider("template.level", "sliders", "template.level"),
    ]

    async def start(self):
        # Runs when DashHub starts or when the plugin is turned on. Set up your state here, not in __init__.
        # self.storage keeps data across restarts and updates of the plugin. Every call is awaited.
        self.count = await self.storage.get("count", 0)
        self.on = False
        self.level = 0.5
        self._publish()

    async def stop(self):
        # Runs when DashHub stops or when the plugin is turned off. Close connections and files here.
        pass

    async def configure(self):
        # Runs after the user saves the settings. self.config already holds the new values.
        self._publish()

    async def poll(self):
        # Whatever poll() returns replaces the plugin's state. Return None to leave it unchanged.
        # Keep it fast: run blocking work with `await asyncio.to_thread(...)`.
        return self._state()

    def status(self):
        # A short line shown under the plugin in the editor, or None when everything is fine.
        # Return "text", or ("ok" | "warn" | "error", "text"), or add a third item naming the setting at fault.
        # self.error holds the message of the last exception raised by poll() or start().
        if self.error:
            return "error", self.t("template.error", error=self.error)
        return None

    def routes(self):
        # Extra HTTP routes, served at /p/<id>/<name>. Every screen allowed to connect can reach
        # them, so check req.remote against 127.0.0.1 and ::1 for anything only the PC should see.
        return [("GET", "summary", self._summary)]

    async def _summary(self, req):
        return web.json_response(self._state())

    # An action becomes a step a button can run. Its fields become the method's arguments.
    # short= adds a ready-made button to the library; icon_on and active light it up from state.
    @action("add", "template.add_to_the_counter", icon="plus", short="template.add", fields=[
        field("amount", "template.amount", kind="number", help="template.amount_help"),
    ])
    async def add(self, amount=None):
        # Left empty, the amount falls back to the "step" setting.
        self.count += int(amount if amount not in (None, "") else self.config.get("step") or 1)
        await self.storage.set("count", self.count)
        self._publish()

    @action("reset", "template.reset_the_counter", icon="x", short="template.reset")
    async def reset(self):
        self.count = 0
        await self.storage.delete("count")
        self._publish()
        self.notify(self.t("template.counter_reset"))

    @action("toggle", "template.turn_on_or_off", icon="power", short="template.switch", active="template.on")
    def toggle(self):
        self.on = not self.on
        self._publish()

    # A control drives a slider. The method gets value between 0 and 1.
    # value= and muted= are state paths the slider reads back. tap= runs when the slider's icon is tapped.
    @control("level", "template.level", icon="sliders", value="template.level", muted="template.off", tap="template.toggle")
    async def set_level(self, value):
        self.level = round(value, 2)
        self._publish()

    def _state(self):
        return {
            "count": self.count,
            "on": self.on,
            "off": not self.on,
            "level": self.level,
            "label": self.config.get("label") or "",
        }

    def _publish(self):
        # publish() pushes the state to every screen right away, without waiting for the next poll.
        self.publish(self._state())
