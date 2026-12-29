import re
from html import unescape as entities

NOTES = 8000
SHOWN_NOTES = 4000
SHOWN_GUESTS = 30
# What Google adds at the end of the notes of an event that has a Meet call.
MEET = re.compile(r"-::~:~::[~:]*-.*?(?:-::~:~::[~:]*-|\Z)", re.S)
HTML = re.compile(r"</?(?:a|b|br|div|html|i|li|ol|p|span|table|u|ul)\b[^<>]*>", re.I)
BREAK = re.compile(r"<br\b[^<>]*>|</(?:p|div|li|tr|h[1-6])>", re.I)
HIDDEN = re.compile(r"<(style|script|head)\b.*?</\1>", re.S | re.I)
CALL = re.compile(r"https://(?:[\w-]+\.)*(?:meet\.google\.com|zoom\.us/(?:j|my|w|s)|teams\.(?:microsoft|live)\.com|webex\.com|whereby\.com|facetime\.apple\.com|meet\.jit\.si)/[^\s<>\"')\]]+", re.I)
STATES = {"ACCEPTED": "yes", "DECLINED": "no", "TENTATIVE": "maybe"}


def unescape(value):
    return re.sub(r"\\(.)", lambda m: "\n" if m[1] in "nN" else m[1], value)


def readable(text):
    if HTML.search(text):
        text = entities(re.sub(r"<[^<>]*>", "", BREAK.sub("\n", HIDDEN.sub("", text))))
    lines = "\n".join(" ".join(line.split()) for line in text.splitlines())
    return re.sub(r"\n{3,}", "\n\n", lines).strip()[:SHOWN_NOTES]


def who(params, value):
    name = params.get("CN", "").strip()
    return name or re.sub(r"^mailto:", "", value.strip(), flags=re.I)


def details(raw):
    def text(key):
        return unescape(raw[key][0][1]).strip() if raw.get(key) else ""

    notes = text("DESCRIPTION")
    found = CALL.search(f"{text('LOCATION')}\n{entities(notes)}")
    call = text("X-GOOGLE-CONFERENCE") or text("X-MICROSOFT-SKYPETEAMSMEETINGURL") or (found[0] if found else "")
    call = call if call.lower().startswith("https://") else ""
    link = call or text("URL")
    people = [{"name": who(params, value), "state": STATES.get(params.get("PARTSTAT", "").upper(), "")}
              for params, value in raw.get("ATTENDEE", ()) if params.get("CUTYPE", "").upper() not in ("ROOM", "RESOURCE")]
    people = [p for p in people if p["name"]]
    return {"notes": readable(MEET.sub("", notes)), "link": link if link.lower().startswith(("https://", "http://")) else "", "call": bool(call),
            "organizer": who(*raw["ORGANIZER"][0]) if raw.get("ORGANIZER") else "", "guests": people[:SHOWN_GUESTS], "more": max(0, len(people) - SHOWN_GUESTS)}
