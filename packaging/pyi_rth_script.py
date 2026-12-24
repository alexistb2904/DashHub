import sys

# Agents run these two at every tool call, so they start before the server is loaded. Any other script goes through run_script.
if sys.argv[1:2] == ["--script"] and sys.argv[2:3] in (["agents/approval_hook.py"], ["agents/statusline.py"]):
    import os

    path = os.path.join(sys._MEIPASS, "plugins", *sys.argv[2].split("/"))
    sys.argv = [path, *sys.argv[3:]]
    with open(path, "rb") as file:
        exec(compile(file.read(), path, "exec"), {"__name__": "__main__", "__file__": path})
    sys.exit()
