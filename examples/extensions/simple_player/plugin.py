import time

from dashhub.api import Plugin, action, field, player

# Stands for the player you connect: replace it with calls to your own.
TRACKS = [("First light", "The Examples", 184), ("Second wind", "The Examples", 201), ("Third time", "The Examples", 156)]


class SimplePlayer(Plugin):
    id = "simple_player"
    name = "simple_player.name"
    description = "simple_player.description"
    icon = "music"
    reads = ()

    # player() declares the widget with the layouts, progress bar and lyrics settings every DashHub player has.
    widgets = [player("simple_player.player", "simple_player.name",
                      may=["simple_player.toggle", "simple_player.next", "simple_player.prev", "simple_player.seek"])]

    async def start(self):
        self.index, self.playing, self.pos, self.at = 0, False, 0, time.time()
        self._publish()

    @action("toggle", "simple_player.toggle", icon="play", icon_on="pause", active="simple_player.playing", short="simple_player.toggle")
    def toggle(self):
        self._move(self._now())
        self.playing = not self.playing
        self._publish()

    @action("next", "simple_player.next", icon="next")
    def next(self):
        self._skip(1)

    @action("prev", "simple_player.prev", icon="prev")
    def prev(self):
        self._skip(-1)

    @action("seek", "simple_player.seek", fields=[field("pos", "simple_player.position", kind="number")], hidden=True)
    def seek(self, pos=0):
        self._move(min(max(float(pos), 0), TRACKS[self.index][2]))
        self._publish()

    def _skip(self, step):
        self.index = (self.index + step) % len(TRACKS)
        self._move(0)
        self._publish()

    def _move(self, pos):
        self.pos, self.at = pos, time.time()

    def _now(self):
        return min(self.pos + (time.time() - self.at if self.playing else 0), TRACKS[self.index][2])

    def _publish(self):
        # `at` is when `pos` was measured: the widget moves the bar by itself, without a poll every second.
        title, artist, dur = TRACKS[self.index]
        self.publish({"has": True, "title": title, "artist": artist, "dur": dur, "pos": self.pos, "at": self.at, "playing": self.playing})
