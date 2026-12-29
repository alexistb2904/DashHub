import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.builtin import system as hardware  # noqa: E402
from dashhub.builtin.system import slug  # noqa: E402

assert [slug(n) for n in ("C:", "/", "/mnt/data", "Wi-Fi", "Connexion réseau 2", "vEthernet (WSL)")] == \
    ["c", "root", "mnt_data", "wi_fi", "connexion_r_seau_2", "vethernet_wsl"]

real_psutil = hardware.psutil
hardware.psutil = NS(sensors_temperatures=lambda: {"acpitz": [NS(current=27.8)], "k10temp": [NS(current=61.4), NS(current=58.0)]},
                     sensors_fans=lambda: {"nct6798": [NS(current=0), NS(current=1180)]})
assert hardware.board_sensors() == {"cpu_temp": 61, "fan_rpm": 1180}
hardware.psutil = NS()
assert hardware.board_sensors() == {}
hardware.psutil = real_psutil

print("board sensors: ok")
