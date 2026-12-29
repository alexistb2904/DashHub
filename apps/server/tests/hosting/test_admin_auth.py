import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.hosting.admin_auth import AdminAuth, Limits, network_allowed  # noqa: E402


def test_admin_auth(folder):
    now = [1_000.0]
    auth = AdminAuth(folder / "admin.json", clock=lambda: now[0])
    code = auth.setup_code()
    assert code and len(code) == 14 and not auth.configured
    restarted = AdminAuth(folder / "admin.json", clock=lambda: now[0])
    assert restarted.setup_code(saved=code + "\n") == code, "the saved code survives a restart"
    assert AdminAuth(folder / "admin.json").setup_code(saved="AAAA-BBBB-CCCC") != "AAAA-BBBB-CCCC", "a stale saved code is replaced"
    auth = AdminAuth(folder / "admin.json", clock=lambda: now[0])
    code = auth.setup_code()
    try:
        auth.setup("WRONG-CODE-0000", "long enough password")
        raise AssertionError("a wrong setup code must be refused")
    except PermissionError:
        pass
    try:
        auth.setup(code, "short")
        raise AssertionError("a short password must be refused")
    except ValueError:
        pass
    token = auth.setup(code.lower().replace("-", ""), "correct horse battery")
    assert auth.configured and auth.session(token) and auth.setup_code() is None
    stored = json.loads((folder / "admin.json").read_text())
    assert "correct horse" not in json.dumps(stored) and token not in json.dumps(stored), "only hashes are stored"
    again = AdminAuth(folder / "admin.json", clock=lambda: now[0])
    assert again.session(token) and again.login("correct horse battery")
    cli = AdminAuth(folder / "admin.json", clock=lambda: now[0])
    cli.close_all()
    assert not again.session(token), "`admin sessions` signs out a running server's browsers"
    token = again.login("correct horse battery")
    fresh = cli.reset()
    assert not again.configured and not again.session(token), "`admin reset` reaches a running server"
    token = again.setup(fresh, "correct horse battery")
    assert cli.configured and cli.session(token)
    try:
        again.login("wrong")
        raise AssertionError
    except PermissionError:
        pass
    now[0] += 31 * 86400
    assert not again.session(token), "sessions end after 30 days"
    fresh = again.login("correct horse battery")
    again.close_session(fresh)
    assert not again.session(fresh)
    new_code = again.reset()
    assert new_code and not again.configured
    limits = Limits()
    for _ in range(Limits.FAILS):
        limits.failed("192.168.1.9", now=0)
    assert limits.blocked("192.168.1.9", now=1) and not limits.blocked("192.168.1.9", now=Limits.LOCKOUT + 1)
    assert network_allowed("192.168.1.4", "lan") and network_allowed("100.101.1.2", "lan") and network_allowed("127.0.0.1", "lan")
    assert not network_allowed("8.8.8.8", "lan") and network_allowed("8.8.8.8", "any") and not network_allowed("192.168.1.4", "local")


def test_pages_before_access():
    from dashhub.routes.base import refused_page
    from dashhub.routes.hosting import browser_language

    page = refused_page("192.168.1.9", True, "https://192.168.1.2:8771/edit").text
    assert "https://192.168.1.2:8771/edit" in page and "192.168.1.9" in page
    assert "loopback" not in refused_page("127.0.0.1", True, "https://192.168.1.2:8771/edit").text
    assert "192.168.1.9" in refused_page("192.168.1.9").text
    asked = lambda value: browser_language(SimpleNamespace(headers={"Accept-Language": value}))  # noqa: E731
    assert asked("de-CH;q=0.5, fr-FR,fr;q=0.9, en;q=0.8") == "fr"
    assert asked("xx, *;q=0.1") is None and asked("") is None


def main():
    test_pages_before_access()
    with tempfile.TemporaryDirectory(prefix="dashhub-hosting-") as tmp:
        base = Path(tmp)
        test_admin_auth(base)
    print("admin sign-in: ok")


if __name__ == "__main__":
    main()
