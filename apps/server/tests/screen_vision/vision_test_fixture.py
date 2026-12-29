import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.screen_vision import packs


def seed_signed_pack(data, assets):
    release, reason = packs.release_config()
    if not release:
        raise RuntimeError(f"Configure the matching test public key and release: {reason}")
    assets = Path(assets)
    payload = (assets / (release.stem + ".json")).read_bytes()
    signature = (assets / (release.stem + ".json.sig")).read_bytes()
    manifest = packs._manifest(release, payload, signature)
    archive = assets / manifest["archive"]
    if archive.stat().st_size != manifest["size"] or packs._hash_file(archive) != manifest["sha256"]:
        raise RuntimeError("The test archive failed its signed size/hash check")
    target = release.target(data)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        stage = Path(temp) / "stage"
        stage.mkdir()
        packs._install_archive(archive, stage, target, manifest, payload, signature)
    return target / packs._META
