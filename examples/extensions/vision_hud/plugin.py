from dashhub.api import Plugin, field
from dashhub.vision_packs import OCRPackRequired
from dashhub.vision_profiles import VisionCalibrationRequired


class VisionHud(Plugin):
    id = "vision_hud"
    name = "vision_hud.name"
    description = "vision_hud.description"
    icon = "eye"
    opt_in = True
    interval = 0.6
    always = True
    reads = ()
    settings = [field("vision_capture", "vision_hud.capture", kind="bool", default=False)]
    # The owner draws these rectangles in "Calibrate zones". The extension never sees the rest of the screen.
    vision_zones = {
        "kills": {"label": "Kills", "kind": "digits", "threshold": .7},
        "grenades": {"label": "Grenades remaining", "kind": "digits", "threshold": .7},
        "deaths": {"label": "Deaths", "kind": "digits", "threshold": .7},
    }

    async def poll(self):
        empty = dict.fromkeys(self.vision_zones)
        if not self.config.get("vision_capture"):
            return {**empty, "status": "capture_off"}
        try:
            readings = await self.vision.read_calibrated(hz=2)
        except VisionCalibrationRequired:
            return {**empty, "status": "calibrate"}
        except OCRPackRequired:
            return {**empty, "status": "install_ocr"}
        except (OSError, RuntimeError, TimeoutError, ValueError):
            return {**empty, "status": "capture_unavailable"}
        return {key: readings[key]["value"] for key in self.vision_zones} | {"status": "ready"}
