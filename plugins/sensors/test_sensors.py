import importlib.util
import os
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location("sensors_plugin", HERE / "plugin.py")
sensors = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sensors)

host = types.SimpleNamespace(data=Path(os.environ["DASHHUB_DATA"]), deck={}, state={
    "system": {"cpu_temp": 45}, "sensors": {"items": {"wmi_1": {"name": "Pump", "value": 1200, "unit": "rpm"}}}})
plugin = sensors.Sensors(host, HERE)
assert [plugin.stream_deck(w, 1, 1)["faces"][0][k] for w in ({}, {"sensor": "wmi_1"}) for k in ("text", "foot")] == ["45", "°C", "1 200", "rpm"]
assert plugin.stream_deck({"sensor": "gone"}, 1, 1)["faces"][0]["off"]
print("sensors: ok")
