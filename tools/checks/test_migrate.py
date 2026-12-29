"""tools/migrate.py on a small checkout updated from the old folders: nothing changes without --apply, and nothing of the owner is lost."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
import migrate  # noqa: E402

ROOT = HERE.parents[2]
TMP = Path(tempfile.mkdtemp(prefix="dashhub-migrate-")).resolve()


def write(path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8", newline="")


def checkout(name):
    root = TMP / name
    for file in (".gitignore", "apps/website/.gitignore", "apps/android/.gitignore", "apps/android-legacy/.gitignore"):
        write(root / file, (ROOT / file).read_text("utf-8"))
    write(root / "apps/server/dashhub/__init__.py", "")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True, capture_output=True)
    return root


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file() and ".git" not in p.relative_to(root).parts}


def run(root, *args):
    # A unit that does not exist, so that the test never reads the service of the computer it runs on.
    if "--unit" not in args:
        args = (*args, "--unit", str(root / "none.service"))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        migrate.main(args, root)
    return out.getvalue()


def local_files():
    root = checkout("files")
    write(root / "market/.env", "PASSWORD=hunter2")
    write(root / "companion/local.properties", "sdk")
    write(root / "companion/keys/release.jks", "key")
    write(root / "legacy-companion/old-tablet.keystore", "old key")
    write(root / "legacy-companion/android/build/throwaway.jks", "throwaway")
    write(root / "apps/android-legacy/old-tablet.keystore", "new key")
    write(root / "companion/secrets/hidden.jks", "secret")
    write(root / "market/uploads/logo.png", "logo")
    write(root / "data/settings.json", "{}")
    before = tree(root)

    out = run(root)
    assert tree(root) == before, "without --apply nothing changes"
    assert "market/.env would move to apps/website/.env" in out and "hunter2" not in out
    assert "secrets" not in out

    out = run(root, "--apply")
    after = tree(root)
    assert after["apps/website/.env"] == b"PASSWORD=hunter2" and "market/.env" not in after
    assert after["apps/android/local.properties"] == b"sdk" and after["apps/android/keys/release.jks"] == b"key"
    assert after["apps/android-legacy/old-tablet.keystore"] == b"new key", "an existing file is never replaced"
    assert after["legacy-companion/old-tablet.keystore"] == b"old key"
    assert after["companion/secrets/hidden.jks"] == b"secret" and after["data/settings.json"] == b"{}"
    assert "  market/uploads/logo.png" in out, "the other files are named, not moved"
    shown = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "-uall"], capture_output=True, text=True).stdout
    assert ".env" not in shown and ".jks" not in shown and "local.properties" not in shown

    run(root, "--apply")
    assert tree(root) == after, "a second run changes nothing"

    write(root / "market/.env", "again")
    (root / "apps/website/.env").unlink()
    write(root / "apps/website/.gitignore", "")
    assert "git does not ignore" in run(root, "--apply") and (root / "market/.env").exists()


def builds():
    root = checkout("builds")
    for file in ("server/.venv/pyvenv.cfg", "server/dashhub/__pycache__/deck.pyc", "web/node_modules/a/index.js", "web/dist/index.html",
                 "native/clip/target/release/dashhub-clip", "packaging/build/x", "desktop/src-tauri/target/data/x"):
        write(root / file)
    write(root / "web/dist/kept.txt")
    write(root / "packaging/README.md")
    write(root / "server/notes.txt")
    write(root / "server/dashhub/__main__.py")
    write(root / "secrets/key")
    subprocess.run(["git", "-C", str(root), "add", "-f", "web/dist/kept.txt", "packaging/README.md", "server/dashhub/__main__.py"], check=True)
    before = tree(root)

    out = run(root, "--clean")
    assert tree(root) == before and "server/.venv (0.0 MB)" in out, "--clean alone only lists"
    run(root, "--apply")
    assert tree(root) == before

    out = run(root, "--apply", "--clean")
    assert "web/dist kept" in out
    assert (root / "web/dist/index.html").exists() and not (root / "web/node_modules").exists()
    assert not (root / "desktop").exists() and not (root / "native").exists() and not (root / "packaging/build").exists()
    assert "  server/notes.txt" in out and "server/dashhub/__main__.py" not in out, "only the files git does not have are named"
    assert sorted(p.relative_to(root / "server").as_posix() for p in (root / "server").rglob("*.*")) == ["dashhub/__main__.py", "notes.txt"]
    assert (root / "secrets/key").exists() and (root / "packaging/README.md").exists()

    # Without git, nobody can tell what is tracked.
    write(root / "web/node_modules/a/index.js")
    real, migrate.git = migrate.git, lambda *_: None
    try:
        run(root, "--apply", "--clean")
    finally:
        migrate.git = real
    assert (root / "web/node_modules/a/index.js").exists()


def links():
    root, outside = checkout("links"), TMP / "outside"
    write(outside / "target/keep.txt")
    write(outside / "release.jks")
    write(outside / "website.env")
    (root / "native/clip").mkdir(parents=True)
    (root / "web").mkdir()
    (root / "market").mkdir()
    try:
        (root / "native/clip/target").symlink_to(outside / "target", target_is_directory=True)
        (root / "companion").symlink_to(outside, target_is_directory=True)
        (root / "market/.env").symlink_to(outside / "website.env")
    except OSError:
        print("links: this account may not create them, skipped")
        return
    out = run(root, "--apply", "--clean")
    assert "market/.env goes through a link" in out and "native/clip/target goes through a link" in out
    assert (outside / "target/keep.txt").exists() and (outside / "release.jks").exists() and (root / "market/.env").is_symlink()
    assert not (root / "apps/website/.env").exists() and not (root / "apps/android/release.jks").exists()


def service():
    root = checkout("dash hub")
    alias = TMP / "alias"
    alias.symlink_to(root, target_is_directory=True)
    (root / "apps/ui/dist").mkdir(parents=True)
    write(root / "server/.venv/bin/python")
    unit = TMP / "system/dashhub-server.service"
    text = ("[Service]\nEnvironment=DASHHUB_DATA=/var/lib/dashhub\n"
            f"WorkingDirectory={alias}/server\n"
            f"ExecStart={alias}/server/.venv/bin/python -m dashhub --server\n"
            f"ReadOnlyPaths=-{root}/web/dist /srv/other/server {alias}/server-notes {alias}/plugins\n"
            f"# /mnt{alias}/server caf\u00e9")
    write(unit, text)
    write(unit.with_name("dashhub-server.service.d") / "override.conf", f"[Service]\r\nWorkingDirectory={root}/server\r\n")
    run(root, "--unit", str(unit))
    assert unit.read_text("utf-8") == text and not unit.with_name("dashhub-server.service.bak").exists()

    out = run(root, "--unit", str(unit), "--apply", "--clean")
    assert "systemctl daemon-reload" in out and "systemctl restart dashhub-server" in out
    expected = text.replace(f"WorkingDirectory={alias}/server", f"WorkingDirectory={alias}/apps/server").replace(f"-{root}/web/dist", f"-{root}/apps/ui/dist")
    assert unit.read_text("utf-8") == expected
    assert unit.with_name("dashhub-server.service.bak").read_text("utf-8") == text
    assert (unit.with_name("dashhub-server.service.d") / "override.conf").read_bytes() == f"[Service]\r\nWorkingDirectory={root}/apps/server\r\n".encode()
    assert "server/.venv/bin/python stays as it is" in out and (root / "server/.venv/bin/python").exists(), "the Python the service runs is never deleted"

    write(root / "apps/server/.venv/bin/python")
    run(root, "--unit", str(unit), "--apply")
    assert f"ExecStart={alias}/apps/server/.venv/bin/python -m" in unit.read_text("utf-8")
    assert unit.with_name("dashhub-server.service.bak").read_text("utf-8") == text, "the first backup stays"
    assert "nothing to change" in run(root, "--unit", str(unit), "--apply")

    shipped = (ROOT / "deploy/linux/dashhub-server.service").read_text("utf-8")
    write(unit, shipped.replace("/opt/dashhub/apps/server", "/opt/dashhub/server").replace("/opt/dashhub", str(alias)))
    run(root, "--unit", str(unit), "--apply")
    assert unit.read_text("utf-8") == shipped.replace("/opt/dashhub", str(alias)), "the unit of 0.5.6 becomes the current one"

    unit.unlink()
    unit.symlink_to(root / "packaging/linux/dashhub-server.service")
    assert "is a link" in run(root, "--unit", str(unit), "--apply")


def before_the_checkout():
    """What install.sh does: the preview of a tag that is not checked out yet, then each half on its own."""
    root = TMP / "before"
    write(root / "server/dashhub/__init__.py", "")
    write(root / ".gitignore", ".venv/\n__pycache__/\n")
    commit = lambda: [subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True) for args in
                      (("add", "."), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "t"))]
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    commit()
    subprocess.run(["git", "-C", str(root), "tag", "old"], check=True)
    subprocess.run(["git", "-C", str(root), "mv", "server", "server.tmp"], check=True)
    (root / "apps").mkdir()
    subprocess.run(["git", "-C", str(root), "mv", "server.tmp", "apps/server"], check=True)
    for file in (".gitignore", "apps/website/.gitignore"):
        write(root / file, (ROOT / file).read_text("utf-8"))
    commit()
    subprocess.run(["git", "-C", str(root), "tag", "new"], check=True)
    subprocess.run(["git", "-C", str(root), "checkout", "-q", "old"], check=True)
    write(root / "server/.venv/bin/python")
    write(root / "market/.env", "PASSWORD=hunter2")
    write(root / "server/notes.txt")
    unit = TMP / "before-unit/dashhub-server.service"
    text = f"[Service]\nWorkingDirectory={root}/server\nExecStart={root}/server/.venv/bin/python -m dashhub\n"
    write(unit, text)
    before = tree(root)

    out = run(TMP, "--root", str(root), "--to", "new", "--unit", str(unit))
    assert tree(root) == before and unit.read_text("utf-8") == text
    assert f"+ WorkingDirectory={root}/apps/server\n" in out and "server/.venv/bin/python stays as it is" in out
    assert "market/.env would move to apps/website/.env" in out and "hunter2" not in out
    assert "  server/notes.txt" in out and "server/dashhub/__init__.py" not in out, "what the checkout replaces is not a leftover"
    assert "--apply to do it" not in out and "systemctl" not in out

    for args, why in ((("--to", "old"), "has no apps/server/dashhub"), (("--to", "missing"), "has no apps/server/dashhub"),
                      (("--to", "new", "--apply"), 2), (("--only", "files", "--apply", "--clean"), 2)):
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                run(TMP, "--root", str(root), "--unit", str(unit), *args)
        except SystemExit as stop:
            assert stop.code == why or str(why) in str(stop.code), (args, stop.code)
        else:
            raise AssertionError(f"{args} is refused")
    assert tree(root) == before and unit.read_text("utf-8") == text

    subprocess.run(["git", "-C", str(root), "checkout", "-q", "new"], check=True)
    run(TMP, "--root", str(root), "--unit", str(unit), "--only", "service", "--apply")
    assert unit.read_text("utf-8") == text.replace(f"WorkingDirectory={root}/server", f"WorkingDirectory={root}/apps/server")
    assert (root / "market/.env").exists()
    moved = unit.read_text("utf-8")
    out = run(TMP, "--root", str(root), "--unit", str(unit), "--only", "files", "--apply")
    assert "Service" not in out and unit.read_text("utf-8") == moved
    assert (root / "apps/website/.env").read_text("utf-8") == "PASSWORD=hunter2" and not (root / "market/.env").exists()


def too_early():
    try:
        run(TMP / "nothing")
    except SystemExit as stop:
        assert "still has the old folders" in str(stop)
    else:
        raise AssertionError("an old checkout is refused")


try:
    local_files()
    builds()
    links()
    if os.name != "nt":
        service()
        before_the_checkout()
    too_early()
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print("migrate: all assertions passed")
