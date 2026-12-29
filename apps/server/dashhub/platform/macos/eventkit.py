import datetime as dt
import threading

EVENTS, REMINDERS = 0, 1
FULL_ACCESS = 3
CANCELED, DECLINED = 3, 3
FREE = 1
SUBSCRIPTION, BIRTHDAYS = 3, 4
STATES = {2: "ACCEPTED", 3: "DECLINED", 4: "TENTATIVE"}
ANSWER = 120
FETCH = 20

_lock = threading.Lock()
_kept = []


def _store():
    if not _kept:
        from EventKit import EKEventStore

        _kept.append(EKEventStore.alloc().init())
    return _kept[0]


def _fresh(kind):
    # Never asks: macOS would show its question on its own, long after the click.
    if not allowed(kind):
        raise PermissionError("macOS keeps the calendars or reminders closed")
    store = _store()
    store.reset()
    return store


def allowed(kind):
    from EventKit import EKEventStore

    return EKEventStore.authorizationStatusForEntityType_(kind) == FULL_ACCESS


def ask(kind):
    """Shows macOS's question. It comes up once: after a no, only System Settings changes the answer."""
    if allowed(kind):
        return True
    store, answered = _store(), threading.Event()

    def done(granted, error):
        answered.set()

    name = "requestFullAccessToEventsWithCompletion_" if kind == EVENTS else "requestFullAccessToRemindersWithCompletion_"
    if hasattr(store, name):
        getattr(store, name)(done)
    else:
        store.requestAccessToEntityType_completion_(kind, done)
    answered.wait(ANSWER)
    return allowed(kind)


def text(value):
    return str(value or "").strip()


def lists(kind):
    import objc

    with _lock, objc.autorelease_pool():
        found = [(text(c.calendarIdentifier()), text(c.title()), text(c.source().title()) if c.source() else "", c.type())
                 for c in _fresh(kind).calendarsForEntityType_(kind) or ()]
    titles = [title for _, title, _, _ in found]
    return [{"id": ident, "name": f"{title} ({account})" if account and titles.count(title) > 1 else title, "on": type not in (SUBSCRIPTION, BIRTHDAYS)}
            for ident, title, account, type in found]


def _person(p):
    if p is None:
        return ""
    url = text(p.URL().resourceSpecifier()) if p.URL() else ""
    return text(p.name()) or (url if "@" in url else "")


def _day(stamp):
    return dt.datetime.fromtimestamp(stamp).date()


def _event(e):
    guests = list(e.attendees() or ())
    if e.status() == CANCELED or any(g.isCurrentUser() and g.participantStatus() == DECLINED for g in guests):
        return None
    start, end = e.startDate().timeIntervalSince1970(), e.endDate().timeIntervalSince1970()
    if e.isAllDay():
        # The end is the last second of the last day, and an ICS file wants the day after it.
        first = _day(start)
        start, end = first.isoformat(), (max(first, _day(end - 1)) + dt.timedelta(days=1)).isoformat()
    else:
        start, end = (dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat() for t in (start, end))
    return {"uid": text(e.calendarItemIdentifier()), "title": text(e.title()), "start": start, "end": end, "location": text(e.location()),
            "free": e.availability() == FREE, "notes": text(e.notes()), "link": text(e.URL().absoluteString()) if e.URL() else "",
            "organizer": _person(e.organizer()), "guests": [(_person(g), STATES.get(g.participantStatus(), "")) for g in guests]}


def events(calendar, lo, hi):
    import objc
    from Foundation import NSDate

    with _lock, objc.autorelease_pool():
        store = _fresh(EVENTS)
        found = store.calendarWithIdentifier_(calendar)
        if found is None:
            raise LookupError(calendar)
        dates = (NSDate.dateWithTimeIntervalSince1970_(t.timestamp()) for t in (lo, hi))
        query = store.predicateForEventsWithStartDate_endDate_calendars_(*dates, [found])
        return [e for e in map(_event, store.eventsMatchingPredicate_(query) or ()) if e]


def _due(parts):
    """(seconds since the epoch, whether the reminder has a time and not only a day)."""
    from Foundation import NSCalendar

    # A part that is not there comes back as a huge number.
    if parts is None or not 0 < parts.year() < 10000:
        return None, False
    date = NSCalendar.calendarWithIdentifier_("gregorian").dateFromComponents_(parts)
    return (int(date.timeIntervalSince1970()) if date else None), 0 <= parts.hour() < 24


def reminders(wanted):
    import objc

    with _lock, objc.autorelease_pool():
        store = _fresh(REMINDERS)
        chosen = [c for c in store.calendarsForEntityType_(REMINDERS) or () if text(c.calendarIdentifier()) in wanted]
        if not chosen:
            return []
        answered, found = threading.Event(), []

        def done(items):
            found.extend(items or ())
            answered.set()

        store.fetchRemindersMatchingPredicate_completion_(
            store.predicateForIncompleteRemindersWithDueDateStarting_ending_calendars_(None, None, chosen), done)
        if not answered.wait(FETCH):
            raise TimeoutError("Reminders did not answer")
        out = []
        for r in found:
            when, timed = _due(r.dueDateComponents())
            out.append({"id": text(r.calendarItemIdentifier()), "text": text(r.title()), "when": when, "timed": timed,
                        "list": text(r.calendar().title()), "repeats": bool(r.hasRecurrenceRules())})
        return out


def complete(ident):
    import objc

    with _lock, objc.autorelease_pool():
        store = _fresh(REMINDERS)
        item = store.calendarItemWithIdentifier_(ident)
        if item is None:
            raise LookupError(ident)
        item.setCompleted_(True)
        saved, error = store.saveReminder_commit_error_(item, True, None)
        if not saved:
            raise RuntimeError(text(error.localizedDescription()) if error else "Reminders refused the change")
