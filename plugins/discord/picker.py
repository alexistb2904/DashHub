"""Presses a program in the window where Discord asks what to share, through what Windows gives screen readers.
Discord takes a program from another app only when it knows it as a game, and offers nothing else to choose one."""
import contextlib
import os
import time

WAIT = 8  # seconds for Discord to open its window and list the programs in it
TILE = "source_"  # the class of the programs and screens Discord lists there


def _windows():
    """The title and the program of each window on the desktop, the front one first."""
    import psutil
    import win32gui
    import win32process

    found = []

    def visit(hwnd, _):
        title = win32gui.GetWindowText(hwnd).strip()
        if title and win32gui.IsWindowVisible(hwnd):
            try:
                found.append((hwnd, title, os.path.basename(psutil.Process(win32process.GetWindowThreadProcessId(hwnd)[1]).exe()).lower()))
            except (psutil.Error, OSError):
                found.append((hwnd, title, ""))

    win32gui.EnumWindows(visit, None)
    return found


def choose(windows, process, tiles):
    """The tile of the program's front window. None when a window of another program goes by the same title: nobody shares a window they didn't pick."""
    for _, title, owner in windows:
        if owner == process.lower() and title in tiles and all(o == owner for _, name, o in windows if name == title):
            return tiles[title]
    return None


def pick(process, over):
    """Starts the share of this program from Discord's window. False when it isn't found there, which leaves the choice to the owner.
    `over` says whether to give up: the share began or another press took over."""
    import comtypes
    import comtypes.client
    import win32gui

    from dashhub.platform.windows.windowing import bring_forward

    before = win32gui.GetForegroundWindow()
    raised = done = False
    comtypes.CoInitialize()
    try:
        uia = comtypes.client.GetModule("UIAutomationCore.dll")
        reader = comtypes.client.CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
        buttons = reader.CreatePropertyCondition(uia.UIA_ControlTypePropertyId, uia.UIA_ButtonControlTypeId)
        until = time.monotonic() + WAIT
        while time.monotonic() < until and not over():
            windows = _windows()
            tiles = {}
            for hwnd, _, owner in windows:
                if owner.startswith("discord"):
                    if not raised:  # Discord draws nothing while other windows cover it: the choice never opens
                        raised = True
                        bring_forward(hwnd)
                    found = reader.ElementFromHandle(hwnd).FindAll(uia.TreeScope_Descendants, buttons)
                    for button in (found.GetElement(i) for i in range(found.Length)):
                        if (button.CurrentClassName or "").startswith(TILE):
                            tiles.setdefault((button.CurrentName or "").strip(), button)
            tile = choose(windows, process, tiles)
            if tile and not over():
                tile.GetCurrentPattern(uia.UIA_InvokePatternId).QueryInterface(uia.IUIAutomationInvokePattern).Invoke()
                done = True
                break
            time.sleep(0.2)
    except (comtypes.COMError, OSError, ValueError, RuntimeError) as e:  # ValueError: Discord closed the window while it was read
        print(f"discord: the program could not be picked in Discord's window: {e!r}", flush=True)
    finally:
        comtypes.CoUninitialize()
    if raised and done and before:
        with contextlib.suppress(RuntimeError):
            bring_forward(before)
    return done
