from dashhub.api import Plugin, action, field


class LiveWidget(Plugin):
    id = "live_widget"
    name = "live_widget.name"
    description = "live_widget.description"
    icon = "clock"
    interval = 1
    on_demand = True
    reads = ()

    # quick=True also shows the setting in the settings of the widget.
    settings = [field("target", "live_widget.target", kind="number", default=60, quick=True, help="live_widget.target_help")]

    # w and h count half buttons. `may` lists the only actions widget.js can run.
    widgets = [
        dict(type="live_widget.stopwatch", label="live_widget.stopwatch", icon="clock", w=4, h=2, may=["live_widget.toggle"],
             fields=[field("bar", "live_widget.show_bar", kind="bool", default=True)]),
    ]

    async def start(self):
        self.seconds, self.running = 0, False
        self.publish(self._state())

    async def configure(self):
        self.publish(self._state())

    async def poll(self):
        if self.running:
            self.seconds += self.interval
        return self._state()

    @action("toggle", "live_widget.start_or_stop", icon="play", icon_on="pause", active="live_widget.running", short="live_widget.start_or_stop")
    def toggle(self):
        self.running = not self.running
        self.publish(self._state())

    def _state(self):
        return {"seconds": self.seconds, "running": self.running, "target": self.config.get("target") or 60}
