from aiohttp import web

from dashhub.api import LYRICS_NO_CREDIT, Plugin, field
from dashhub.media.audio_capture import sources

ROUND = ["ring", "halo", "orbit", "pulse", "echo", "cosmos"]
FLAT = ["bars", "center", "blocks", "dots", "line", "waves", "ridge", "aurora", "heat"]
COUNTED = "style=bars|center|blocks|dots|ring|orbit|cosmos"
GROUPS = {"output": "visualizer.outputs", "app": "visualizer.apps", "input": "visualizer.microphones"}
DEFAULTS = {"all": "visualizer.everything", "output:default": "visualizer.default_output", "input:default": "visualizer.default_input"}


def style(names):
    return field("style", "visualizer.style", kind="variant", default=names[0], choices=[[name, f"visualizer.style_{name}"] for name in names])


SOUND = [
    field("sources", "visualizer.sources", kind="levels", url="/p/visualizer/sources", custom=True, icon="volume", icon_off="volume-off",
          placeholder="visualizer.add_source", default=[{"value": "all", "label": "", "level": 100}], help="visualizer.sources_help", section="visualizer.sound"),
    field("sensitivity", "visualizer.sensitivity", kind="range", default=100, min=25, max=300, step=5, plus="%", help="visualizer.sensitivity_help"),
    field("smooth", "visualizer.smooth", kind="range", default=40, min=0, max=100, step=5, plus="%", help="visualizer.smooth_help"),
]
SHAPE = [
    field("count", "visualizer.count", kind="range", default=48, min=8, max=128, step=4, when=COUNTED),
    field("thick", "visualizer.thick", kind="range", default=60, min=15, max=100, step=5, plus="%", when=COUNTED),
]
COVER = field("cover", "visualizer.cover", kind="select", default="spin", when="style=" + "|".join(ROUND),
              choices=[["spin", "visualizer.cover_spin"], ["still", "visualizer.cover_still"], ["off", "visualizer.cover_off"]])
COLORS = [
    field("palette", "visualizer.palette", kind="variant", default="cover", section="visualizer.colors",
          choices=[["cover", "visualizer.palette_cover"], ["accent", "visualizer.palette_accent"], ["rainbow", "visualizer.palette_rainbow"]]),
    field("bar", "visualizer.color_bar", kind="inkcolor"),
    field("bar2", "visualizer.color_bar2", kind="inkcolor"),
    field("peak", "visualizer.color_peak", kind="inkcolor"),
    field("light", "visualizer.light", kind="bool", default=True),
    field("glow", "visualizer.color_glow", kind="inkcolor", when="light"),
]
EXPAND = field("expand", "visualizer.expand", kind="bool", default=True)


class Visualizer(Plugin):
    id = "visualizer"
    name = "visualizer.name"
    description = "visualizer.description"
    icon = "mic-wave"
    keywords = ("equalizer", "spectrum", "audio", "music", "spotify", "lyrics", "égaliseur", "visualiseur", "musique", "paroles")
    on_demand = True
    reads = ("media",)
    widgets = [
        dict(type="visualizer.sound", label="visualizer.sound_widget", icon="mic-wave", w=8, h=4, may=[], fields=[
            style([*FLAT[:4], *ROUND, *FLAT[4:]]),
            *SHAPE,
            field("mirror", "visualizer.mirror", kind="bool", default=False, when="style=bars|center|blocks|dots|waves|aurora"),
            field("peaks", "visualizer.peaks", kind="bool", default=True, when="style=bars|blocks|dots"),
            COVER,
            field("title", "visualizer.title", kind="bool", default=False),
            EXPAND,
            *SOUND,
            *COLORS,
        ]),
        dict(type="visualizer.lyrics", label="visualizer.lyrics_widget", icon="music", w=12, h=6, lyrics=True, may=[], keywords=["karaoke", "karaoké"], fields=[
            style(ROUND),
            field("place", "visualizer.place", kind="select", default="", help="visualizer.place_help", choices=[
                ["", "visualizer.place_auto"], ["around", "visualizer.place_around"], ["side", "visualizer.place_side"], ["stack", "visualizer.place_stack"]]),
            *SHAPE,
            COVER,
            LYRICS_NO_CREDIT,
            EXPAND,
            *SOUND,
            *COLORS,
        ]),
    ]

    def routes(self):
        return [("GET", "sources", self.sources)]

    async def sources(self, req):
        if req.get("role") != "admin":
            raise web.HTTPForbidden()
        return web.json_response([{"value": source, "label": self.t(DEFAULTS[source]) if source in DEFAULTS else name,
                                   "group": self.t(GROUPS.get(source.partition(":")[0], "visualizer.outputs"))} for source, name in await sources()])
