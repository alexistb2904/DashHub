"""A bundled extension that is off keeps what the editor and the pages read of it, not its code: host.awake() loads that again."""
import inspect
import sys

from ..api import Plugin

FACTS = [name for name, value in vars(Plugin).items() if name[0] != "_" and not callable(value) and not hasattr(value, "__get__")]
# What DashHub asks of an extension that is off: a screen can show the readings a linked machine makes with its own copy of it.
ANSWERED = ("redact", "hide_commands", "speakers")


class Asleep(Plugin):
    def __init__(self, plugin):
        super().__init__(plugin.host, plugin.folder)
        self.builtin, self.config = plugin.builtin, plugin.config
        self._declared = {kind: {key: (meta, None) for key, (meta, _) in plugin.declared(kind).items()} for kind in ("action", "control")}

    def wake(self, cls):
        """In place: another extension may hold this object since before it was turned on."""
        slept = type(self), vars(self)
        self.__class__, self.__dict__ = cls, {}
        try:
            self.__init__(slept[1]["host"], slept[1]["folder"])
        except BaseException:
            self.__class__, self.__dict__ = slept
            raise
        return self

    def declared(self, kind):
        return self._declared[kind]

    @property
    def storage(self):
        return self.host.awake(self).storage

    def __getattr__(self, name):
        if name[0] == "_":
            raise AttributeError(name)
        try:
            return getattr(self.host.awake(self), name)
        except Exception as e:
            raise AttributeError(name) from e


def _answer(name):
    return lambda self, *args: getattr(self.host.awake(self), name)(*args)


def can_sleep(plugin):
    """Not when a fact or the missing settings depend on more than the class. `reads` is only read of an extension that is on."""
    cls = type(plugin)
    return (plugin.opt_in and not plugin.host.enabled(plugin) and cls.missing_settings is Plugin.missing_settings
            and not any(isinstance(inspect.getattr_static(cls, name), property) for name in FACTS if name != "reads"))


def asleep(plugin):
    facts = {name: getattr(plugin, name) for name in FACTS if name != "reads"}
    answers = {name: _answer(name) for name in ANSWERED if getattr(type(plugin), name) is not getattr(Plugin, name)}
    return type("Asleep", (Asleep,), facts | answers)(plugin)


def unload(folder):
    name = f"dashhub_ext_{folder.name}"
    for module in [m for m in sys.modules if m == name or m.startswith(name + ".")]:
        del sys.modules[module]
