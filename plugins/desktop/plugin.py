from dashhub.api import Plugin


class Desktop(Plugin):
    id = "desktop"
    keywords = ["Rainmeter", "Übersicht", "core.desktop_kw"]
    # Off until wanted: it puts widgets over the wallpaper and keeps them running.
    opt_in = True
    name = "core.desktop"
    icon = "computer"
    description = "core.desktop_help"
    setup_help = "core.desktop_setup_help"

    async def start(self):
        await self.host.desktop.start()

    async def stop(self):
        self.host.desktop.stop()
