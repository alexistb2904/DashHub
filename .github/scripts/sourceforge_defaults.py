#!/usr/bin/env python3
"""Reconcile the public SourceForge installer defaults against GitHub releases."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from urllib.error import URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

REPO = "alexistb2904/DashHub"
SF = "https://sourceforge.net/projects/dashhub"
MIRROR = "https://downloads.sourceforge.net/project/dashhub"
TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
SHA = re.compile(r"sha256:([a-f0-9]{64})")


class SyncError(Exception):
    pass


@dataclass(frozen=True)
class Installer:
    platform: str
    path: str
    size: int
    sha256: str


@contextmanager
def request(url, data=None, method="GET", token=None):
    if url.startswith("https://api.github.com/"):
        headers = {"User-Agent": "DashHub-SourceForge-release-sync/1.0", "Accept": "application/vnd.github+json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        with urlopen(Request(url, headers=headers), timeout=45) as response:
            yield response
        return

    # SourceForge documents curl for its release API. The key stays in stdin,
    # and writes do not follow redirects. Public mirror reads follow HTTPS redirects.
    # A slow mirror may take minutes for the AppImage: only a stalled one is dropped early.
    args = ["curl", "--silent", "--show-error", "--fail", "--connect-timeout", "20", "--max-time", "600",
            "--speed-limit", "50000", "--speed-time", "60",
            "--proto", "=https", "--proto-redir", "=https"]
    if method == "PUT":
        args += ["--request", "PUT", "--header", "Accept: application/json",
                 "--header", "Content-Type: application/x-www-form-urlencoded", "--data-binary", "@-"]
    else:
        args += ["--location"]
    with subprocess.Popen(args + [url], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as process:
        try:
            if data:
                process.stdin.write(data)
            process.stdin.close()
            yield process.stdout
            if code := process.wait():
                status = re.search(rb"returned error: (\d{3})", process.stderr.read())
                raise SyncError(f"SourceForge HTTP request failed ({method}, "
                                f"{f'HTTP {status[1].decode()}' if status else f'curl {code}'}).")
        except BaseException:
            process.kill()
            raise


def get_json(url, token=None):
    with request(url, token=token) as response:
        body = response.read()
    return json.loads(body)


def version(tag):
    match = TAG.fullmatch(tag)
    return tuple(map(int, match.groups())) if match else None


def latest_release(token=None):
    # Server and Companion have independent tags. Only desktop vX.Y.Z releases qualify.
    # Check more pages if releases proliferate; lists come newest-first by creation date.
    candidates = []
    for page in range(1, 21):
        releases = get_json(f"https://api.github.com/repos/{REPO}/releases?per_page=100&page={page}", token)
        if not isinstance(releases, list):
            raise SyncError("GitHub release listing did not return an array.")
        candidates.extend(r for r in releases if version(r.get("tag_name", ""))
                          and not r.get("draft") and not r.get("prerelease") and r.get("published_at"))
        if len(releases) < 100:
            break
    else:
        raise SyncError("Too many releases to safely identify the newest desktop version.")
    if not candidates:
        raise SyncError("No published stable desktop releases found.")
    return max(candidates, key=lambda release: version(release["tag_name"]))


def installers(release):
    tag = release["tag_name"]
    ver = tag.removeprefix("v")
    names = {
        "windows": f"DashHub_{ver}_x64-setup.exe",
        "linux": f"DashHub_{ver}_amd64.AppImage",
        "mac": f"DashHub_{ver}_aarch64.dmg",
    }
    assets = {asset["name"]: asset for asset in release.get("assets", [])}
    result = []
    for platform, name in names.items():
        asset = assets.get(name, {})
        digest = SHA.fullmatch(asset.get("digest") or "")
        size = asset.get("size", 0)
        if asset.get("state") != "uploaded" or not digest or not isinstance(size, int) or size <= 0:
            raise SyncError(f"GitHub asset missing or lacks uploaded size/SHA256: {name}")
        result.append(Installer(platform, f"/{tag}/{name}", size, digest.group(1)))
    return result


def defaults():
    data = get_json(f"{SF}/best_release.json")
    releases = data.get("platform_releases")
    if not isinstance(releases, dict):
        raise SyncError("SourceForge did not return a platform release mapping.")
    return {platform: item.get("filename") for platform, item in releases.items() if isinstance(item, dict)}


def verify_mirror(installer):
    # Hash the real mirror file, not just its name or Content-Length. No disk storage.
    digest = hashlib.sha256()
    size = 0
    with request(MIRROR + quote(installer.path, safe="/")) as response:
        while chunk := response.read(1024 * 1024):
            size += len(chunk)
            if size > installer.size:
                raise SyncError(f"SourceForge returned too many bytes for {installer.path}.")
            digest.update(chunk)
    if size != installer.size or digest.hexdigest() != installer.sha256:
        raise SyncError(f"SourceForge file does not yet match GitHub: {installer.path}")
    print(f"Verified size and SHA256: {installer.path}", flush=True)


def set_default(installer, key):
    # This API accepts the release API key in the PUT body, never in the URL or logs.
    data = urlencode({"default": installer.platform, "api_key": key}).encode()
    with request(f"{SF}/files{quote(installer.path, safe='/')}", data=data, method="PUT") as response:
        body = response.read()
    # Parsed once curl has ended well: a refusal has an empty body, and its HTTP status is what matters.
    result = json.loads(body)
    if result.get("error"):
        raise SyncError(f"SourceForge API rejected {installer.platform} default.")
    setting = result.get("result", {}).get("x_sf", {}).get("default", "")
    if isinstance(setting, str):
        setting = setting.split(",")
    if installer.platform not in setting:
        raise SyncError(f"SourceForge did not confirm {installer.platform} default.")
    print(f"Set {installer.platform}: {installer.path}", flush=True)


def ensure_no_downgrade(current, tag):
    for platform in ("windows", "linux", "mac"):
        path = current.get(platform)
        if isinstance(path, str):
            existing = version(path.strip("/").split("/")[0])
            if existing and existing > version(tag):
                raise SyncError(f"SourceForge already has a newer {platform} default; refusing downgrade.")


def reconcile(token, key, dry_run=False, attempts=4, sleep=time.sleep):
    release = latest_release(token)
    tag = release["tag_name"]
    print(f"Latest stable desktop release: {tag}", flush=True)
    desired = installers(release)
    current = defaults()
    ensure_no_downgrade(current, tag)
    pending = [i for i in desired if current.get(i.platform) != i.path]
    if not pending and not dry_run:
        print("All three defaults already match the latest release.")
        return
    for installer in pending:
        print(f"{installer.platform}: {current.get(installer.platform)} -> {installer.path}", flush=True)
    if not dry_run and not key:
        raise SyncError("Missing SOURCEFORGE_RELEASE_API_KEY; no SourceForge changes made.")
    # Verify all candidates before any change, including the ones already assigned.
    for installer in desired:
        for attempt in range(attempts):
            try:
                verify_mirror(installer)
                break
            except (SyncError, URLError, TimeoutError, OSError):
                if attempt + 1 == attempts:
                    raise SyncError(f"Mirror file not ready after {attempts} checks: {installer.path}")
                print(f"Mirror not ready for {installer.platform}; retrying in 45 seconds.", flush=True)
                sleep(45)
    if dry_run:
        print("Dry run: verified all three files. No SourceForge changes made.")
        return
    # A new release may have appeared while large installers were being checked.
    if latest_release(token)["tag_name"] != tag:
        raise SyncError("A newer desktop release was published during verification; retry.")
    current = defaults()
    ensure_no_downgrade(current, tag)
    for installer in desired:
        if current.get(installer.platform) != installer.path:
            set_default(installer, key)
    # SourceForge's public best_release JSON can be delayed after a successful PUT.
    for _ in range(12):
        current = defaults()
        if all(current.get(i.platform) == i.path for i in desired):
            print(f"Verified public SourceForge defaults for Windows, Linux and macOS: {tag}.", flush=True)
            return
        sleep(15)
    raise SyncError("SourceForge accepted the update but public defaults did not converge yet; rerun to reconcile.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Verify and show the plan without changing SourceForge.")
    args = parser.parse_args()
    try:
        reconcile(os.getenv("GH_TOKEN"), os.getenv("SOURCEFORGE_RELEASE_API_KEY"), args.dry_run)
    except SyncError as error:
        print(f"SourceForge sync: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        # Never echo HTTP response bodies, redirect URLs, or request parameters that might contain credentials.
        print(f"SourceForge sync failed ({type(error).__name__}); retry after checking service availability.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
