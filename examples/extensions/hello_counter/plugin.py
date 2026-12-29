from dashhub.api import Plugin, action, preset


class HelloCounter(Plugin):
    id = "hello_counter"
    name = "hello_counter.name"
    description = "hello_counter.description"
    icon = "plus"
    reads = ()

    # A core "value" widget shows any state between braces: no JavaScript needed.
    presets = [preset("hello_counter.count", "plus", "value", text="{hello_counter.count}", label="hello_counter.count")]

    async def start(self):
        self.count = 0
        self.publish({"count": self.count})

    # `short` adds a ready-made button to the editor's library.
    @action("add", "hello_counter.add_one", icon="plus", short="hello_counter.add_one")
    def add(self):
        self.count += 1
        self.publish({"count": self.count})
