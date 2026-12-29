import re

IDENT = re.compile(r"x-coredata://[\w-]+/ICNote/p\d+")
PART, CELL = chr(30), chr(31)
ANSWER = 60


def run(script):
    from dashhub.platform.macos.builtin import _run

    return _run("/usr/bin/osascript", "-e", f'tell application id "com.apple.Notes"\n{script}\nend tell', timeout=ANSWER)


def awake():
    from dashhub.toolkit.musicapp import processes

    return bool(processes("notes"))


def names():
    answer = run("""set AppleScript's text item delimiters to character id 31
return ((id of notes) as text) & (character id 30) & ((name of notes) as text) & (character id 30) & ((password protected of notes) as text)""")
    if not answer:
        return []
    parts = [part.split(CELL) for part in answer.split(PART)]
    return [(ident, name.strip()) for ident, name, locked in zip(*parts) if ident and locked != "true"]


def note(ident):
    if not IDENT.fullmatch(ident):
        raise LookupError(ident)
    try:
        answer = run(f"""set n to note id "{ident}"
if password protected of n then return ""
return (name of n) & (character id 31) & (plaintext of n)""")
    except RuntimeError as e:
        if "-1728" in str(e):
            raise LookupError(ident) from None
        raise
    name, _, text = answer.partition(CELL)
    first, _, rest = text.strip().partition("\n")
    return name.strip(), (rest if first.strip() == name.strip() else text).strip()
