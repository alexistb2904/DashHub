from dashhub.api import Plugin


class StreamDeck(Plugin):
    id = "streamdeck"
    keywords = ["Elgato"]
    # Off until wanted: while on, DashHub keeps looking for a Stream Deck over USB.
    opt_in = True
    name = "core.streamdeck"
    icon = "elgato"
    description = "core.streamdeck_help"
    setup_help = "core.streamdeck_setup_help"

    async def start(self):
        self.host.streamdeck.start()

    async def stop(self):
        await self.host.streamdeck.stop()
