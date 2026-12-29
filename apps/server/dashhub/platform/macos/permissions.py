"""Only called by the local admin onboarding. Never grant permissions ourselves."""
import platform
import subprocess
import sys

PANES = {
    "accessibility": "Privacy_Accessibility",
    "automation": "Privacy_Automation",
    "network": "Privacy_LocalNetwork",
    "screen": "Privacy_ScreenCapture",
    "files": "Privacy_FilesAndFolders",
    "fulldisk": "Privacy_AllFiles",
    "calendars": "Privacy_Calendars",
    "login": None,
}


def status():
    if sys.platform != "darwin":
        return {"macos": False}
    from ApplicationServices import AXIsProcessTrusted
    import Quartz

    check = getattr(Quartz, "CGPreflightScreenCaptureAccess", None)
    return {"macos": True, "arch": platform.machine(), "accessibility": bool(AXIsProcessTrusted()),
            "screen": bool(check()) if check else None,
            "network": None, "automation": None}


def open_pane(name):
    if name not in PANES:
        raise ValueError("Unknown macOS privacy setting")
    url = ("x-apple.systempreferences:com.apple.LoginItems-Settings.extension" if name == "login" else
           "x-apple.systempreferences:com.apple.preference.security?" + PANES[name])
    subprocess.run(["/usr/bin/open", url],
                   timeout=5, check=True)


def request_accessibility():
    from ApplicationServices import AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt

    AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})
    return status()


def request_automation(target):
    # Fixed target/action only; no shell or arbitrary AppleScript from the client.
    from AppKit import NSWorkspace
    import objc

    targets = {"music": "com.apple.Music", "spotify": "com.spotify.client"}
    if target not in targets:
        raise ValueError("Unknown media app")
    bundle = targets[target]
    with objc.autorelease_pool():
        running = any(str(app.bundleIdentifier() or "") == bundle
                      for app in NSWorkspace.sharedWorkspace().runningApplications())
    if not running:
        return {"automation": "not_running"}
    try:
        # A harmless property query triggers the genuine Apple Events consent dialog.
        result = subprocess.run(["/usr/bin/osascript", "-e",
                                 f'tell application id "{bundle}" to get player state'],
                                capture_output=True, text=True, errors="replace", timeout=60)
    except subprocess.TimeoutExpired:
        return {"automation": "unknown"}
    if result.returncode == 0:
        return {"automation": "granted"}
    return {"automation": "denied" if "-1743" in result.stderr else "unknown"}
