import asyncio

_buses = {}


def _unwrap(value):
    from dbus_fast import Variant

    if isinstance(value, Variant):
        return _unwrap(value.value)
    if isinstance(value, dict):
        return {k: _unwrap(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_unwrap(v) for v in value]
    return value


async def bus(system=False):
    from dbus_fast import BusType
    from dbus_fast.aio import MessageBus

    key = (asyncio.get_running_loop(), system)
    current = _buses.get(key)
    if current is None or not current.connected:
        for old in [k for k in _buses if k[0].is_closed()]:
            _buses.pop(old, None)
        current = await MessageBus(bus_type=BusType.SYSTEM if system else BusType.SESSION).connect()
        _buses[key] = current
    return current


async def call(dest, path, interface, member, signature="", body=(), system=False, timeout=5):
    from dbus_fast import Message, MessageType

    connection = await bus(system)
    reply = await asyncio.wait_for(connection.call(Message(destination=dest, path=path, interface=interface, member=member,
                                                           signature=signature, body=list(body))), timeout)
    if reply.message_type == MessageType.ERROR:
        raise RuntimeError(f"{reply.error_name}: {reply.body[0] if reply.body else ''}")
    return _unwrap(reply.body)


async def get_all(dest, path, interface, system=False):
    return (await call(dest, path, "org.freedesktop.DBus.Properties", "GetAll", "s", [interface], system))[0]


async def get(dest, path, interface, name, system=False):
    return (await call(dest, path, "org.freedesktop.DBus.Properties", "Get", "ss", [interface, name], system))[0]


async def names(system=False):
    return (await call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames", system=system))[0]


async def has(name, system=False):
    try:
        return (await call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "NameHasOwner", "s", [name], system))[0]
    except Exception:
        return False


async def on_signal(rule, handler, system=False):
    from dbus_fast import MessageType

    connection = await bus(system)
    await call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "AddMatch", "s", [rule], system)

    def receive(message):
        if message.message_type == MessageType.SIGNAL:
            try:
                handler(message.member, _unwrap(message.body))
            except Exception:
                pass

    connection.add_message_handler(receive)


async def monitor(rules, handler):
    from dbus_fast import Message
    from dbus_fast.aio import MessageBus

    connection = await MessageBus().connect()
    reply = await connection.call(Message(destination="org.freedesktop.DBus", path="/org/freedesktop/DBus",
                                          interface="org.freedesktop.DBus.Monitoring", member="BecomeMonitor",
                                          signature="asu", body=[list(rules), 0]))
    if reply.error_name:
        connection.disconnect()
        raise RuntimeError(reply.error_name)

    def receive(message):
        try:
            handler(message.member, _unwrap(message.body))
        except Exception:
            pass
        return True

    connection.add_message_handler(receive)
    return connection
