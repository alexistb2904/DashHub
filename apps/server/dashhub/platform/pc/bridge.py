"""Home Assistant sees the PC as one device through MQTT discovery: sensors from the Hub's state, and buttons that run
actions or sequences. Discovery messages are retained, so Home Assistant finds the device again after a restart, and
the broker marks the device offline when the connection drops."""
import json
import re

# key: (state path, component, unit, device class, icon)
SENSORS = {
    "cpu": ("system.cpu", "sensor", "%", None, "mdi:cpu-64-bit"),
    "ram": ("system.ram", "sensor", "%", None, "mdi:memory"),
    "gpu": ("system.gpu", "sensor", "%", None, "mdi:expansion-card"),
    "cpu_temp": ("system.cpu_temp", "sensor", "°C", "temperature", None),
    "gpu_temp": ("system.gpu_temp", "sensor", "°C", "temperature", None),
    "disk": ("system.disk", "sensor", "%", None, "mdi:harddisk"),
    "net_down": ("system.net_down", "sensor", "Mbit/s", "data_rate", "mdi:download"),
    "net_up": ("system.net_up", "sensor", "Mbit/s", "data_rate", "mdi:upload"),
    "locked": ("windows.locked", "binary_sensor", None, None, "mdi:lock"),
    "away": ("windows.away", "binary_sensor", None, None, "mdi:account-off"),
    "idle": ("windows.idle", "sensor", "s", "duration", "mdi:timer-sand"),
    "mic": ("windows.mic", "binary_sensor", None, None, "mdi:microphone"),
    "camera": ("windows.camera", "binary_sensor", None, None, "mdi:webcam"),
}
BUTTONS = {
    "lock": ({"do": "windows.lock"}, "mdi:lock"),
    "sleep": ({"do": "windows.sleep"}, "mdi:power-sleep"),
    "screen_off": ({"do": "windows.screen_off"}, "mdi:monitor-off"),
    "wake_screen": ({"do": "windows.wake_screen"}, "mdi:monitor"),
}
SAFE = re.compile(r"[^A-Za-z0-9_-]+")


def node_id(name):
    return SAFE.sub("_", name.strip().lower()).strip("_")[:40] or "pc"


def read(state, path):
    plugin, _, rest = path.partition(".")
    value = state.get(plugin)
    for part in rest.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def payload(component, value):
    if value is None:
        return None
    if component == "binary_sensor":
        return "ON" if value else "OFF"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


class Discovery:
    """The topics and messages for one device. `label(key)` names an entity in the Hub's language."""

    def __init__(self, prefix, name, label):
        self.prefix = SAFE.sub("_", prefix.strip("/ ")) or "homeassistant"
        self.name = name.strip() or "PC"
        self.node = node_id(self.name)
        self.label = label
        self.base = f"dashhub/{self.node}"
        self.availability = f"{self.base}/status"

    def device(self):
        return {"identifiers": [f"dashhub_{self.node}"], "name": self.name, "manufacturer": "DashHub", "model": "DashHub"}

    def _common(self, key, icon):
        out = {"name": self.label(key), "unique_id": f"dashhub_{self.node}_{key}", "object_id": f"{self.node}_{key}",
               "availability_topic": self.availability, "device": self.device()}
        if icon:
            out["icon"] = icon
        return out

    def config_topic(self, component, key):
        return f"{self.prefix}/{component}/{self.node}/{key}/config"

    def sensor(self, key, component, unit=None, device_class=None, icon=None):
        """(config topic, config message, state topic)."""
        state = f"{self.base}/{key}/state"
        config = {**self._common(key, icon), "state_topic": state}
        if unit:
            config["unit_of_measurement"] = unit
            config["state_class"] = "measurement"
        if device_class:
            config["device_class"] = device_class
        return self.config_topic(component, key), json.dumps(config), state

    def button(self, key, icon=None):
        """(config topic, config message, command topic)."""
        command = f"{self.base}/run/{key}"
        config = {**self._common(key, icon), "command_topic": command, "payload_press": "PRESS"}
        return self.config_topic("button", key), json.dumps(config), command

    def pressed(self, topic):
        """The button key that a message on `topic` presses, or None."""
        head = f"{self.base}/run/"
        return topic[len(head):] if topic.startswith(head) and "/" not in topic[len(head):] else None


def entities(disc, sensors, buttons, commands, sequences):
    """Every entity to announce: [(config topic, config, state or command topic, what)], where `what` is a state path
    for a sensor and a list of actions for a button."""
    out = []
    for key in sensors:
        if key in SENSORS:
            path, component, unit, device_class, icon = SENSORS[key]
            out.append((*disc.sensor(key, component, unit, device_class, icon), (component, path)))
    for name in commands:
        out.append((*disc.sensor(f"command_{name}", "sensor", icon="mdi:console"), ("sensor", f"windows.commands.{name}")))
    for key in buttons:
        if key in BUTTONS:
            actions, icon = BUTTONS[key]
            out.append((*disc.button(key, icon), [actions]))
    for seq_id, seq_name in sequences:
        key = f"sequence_{node_id(seq_id)}"
        topic, config, command = disc.button(key, "mdi:play")
        config = json.dumps({**json.loads(config), "name": seq_name})
        out.append((topic, config, command, [{"do": "flow.call", "sequence": seq_id}]))
    return out
