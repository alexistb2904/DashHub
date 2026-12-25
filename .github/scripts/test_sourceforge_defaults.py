"""Tests never contact GitHub or SourceForge."""

import hashlib
import io
import unittest
from contextlib import contextmanager
from unittest.mock import patch

import sourceforge_defaults as sync


def release(tag="v0.4.6", **fields):
    ver = tag.removeprefix("v")
    names = [f"DashHub_{ver}_x64-setup.exe", f"DashHub_{ver}_amd64.AppImage",
             f"DashHub_{ver}_aarch64.dmg", f"DashHub_{ver}_x64.dmg"]
    return dict(tag_name=tag, draft=False, prerelease=False, published_at="2026-12-21",
                assets=[dict(name=n, size=1, state="uploaded", digest="sha256:" + "a" * 64) for n in names]) | fields


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.release = release()
        self.plan = sync.installers(self.release)
        self.old = {"windows": "/v0.4.2/setup.exe", "linux": "/v0.4.2/linux.AppImage", "mac": "/v0.4.2/mac.dmg"}
        self.current = {item.platform: item.path for item in self.plan}
        for name, value in (("latest_release", patch.object(sync, "latest_release", return_value=self.release)),
                            ("defaults", patch.object(sync, "defaults", return_value=self.old)),
                            ("verify_mirror", patch.object(sync, "verify_mirror")),
                            ("set_default", patch.object(sync, "set_default"))):
            setattr(self, name, value.start())
            self.addCleanup(value.stop)

    def test_exact_filenames(self):
        self.assertEqual(self.plan[0].path, "/v0.4.6/DashHub_0.4.6_x64-setup.exe")
        self.assertEqual(self.plan[1].path, "/v0.4.6/DashHub_0.4.6_amd64.AppImage")
        self.assertEqual(self.plan[2].path, "/v0.4.6/DashHub_0.4.6_aarch64.dmg")

    def test_dry_run_never_puts(self):
        sync.reconcile(None, None, dry_run=True)
        self.assertEqual(self.verify_mirror.call_count, 3)
        self.set_default.assert_not_called()

    def test_noop_when_current(self):
        self.defaults.return_value = self.current
        sync.reconcile(None, "key")
        self.verify_mirror.assert_not_called()
        self.set_default.assert_not_called()

    def test_all_verified_before_any_put(self):
        verified = []
        self.verify_mirror.side_effect = lambda installer: verified.append(installer)
        self.set_default.side_effect = lambda installer, key: self.assertEqual(verified, self.plan)
        self.defaults.side_effect = [self.old, self.old, self.old, self.current]
        sync.reconcile(None, "key", sleep=lambda _: None)
        self.assertEqual(self.set_default.call_count, 3)

    def test_partial_update_only_sets_stale_defaults(self):
        partial = self.old | {"windows": self.current["windows"]}
        self.defaults.side_effect = [partial, partial, self.current]
        sync.reconcile(None, "key")
        self.assertEqual([call.args[0].platform for call in self.set_default.call_args_list], ["linux", "mac"])

    def test_missing_mirror_has_no_writes(self):
        self.verify_mirror.side_effect = sync.SyncError("missing")
        with self.assertRaises(sync.SyncError):
            sync.reconcile(None, "key", attempts=2, sleep=lambda _: None)
        self.assertEqual(self.verify_mirror.call_count, 2)
        self.set_default.assert_not_called()

    def test_new_release_race_has_no_writes(self):
        self.latest_release.side_effect = [self.release, release("v0.4.7")]
        with self.assertRaises(sync.SyncError):
            sync.reconcile(None, "key")
        self.set_default.assert_not_called()

    def test_no_downgrade(self):
        self.defaults.return_value = self.old | {"mac": "/v0.4.9/DashHub_0.4.9_aarch64.dmg"}
        with self.assertRaises(sync.SyncError):
            sync.reconcile(None, "key")
        self.set_default.assert_not_called()

    def test_absent_key_no_writes(self):
        with self.assertRaises(sync.SyncError):
            sync.reconcile(None, None)
        self.set_default.assert_not_called()


class ValidationTests(unittest.TestCase):
    def test_release_filter(self):
        candidates = [release("server-v9.0.0"), release("v5.0.0", draft=True),
                      release("v9.0.0", prerelease=True), release("v0.4.5"),
                      release("v0.4.6"), release("v0.4.10")]
        with patch.object(sync, "get_json", return_value=candidates):
            self.assertEqual(sync.latest_release()["tag_name"], "v0.4.10")

    def test_missing_or_unverifiable_assets(self):
        for result in (release(assets=[]), release(assets=release()["assets"][1:]), release(assets=[dict(release()["assets"][0], digest=None)])):
            with self.assertRaises(sync.SyncError):
                sync.installers(result)

    def test_real_digest_checks_and_rejects_bad_bytes(self):
        expected = b"installer"
        i = sync.Installer("windows", "/v0.4.6/setup.exe", len(expected), hashlib.sha256(expected).hexdigest())
        with patch.object(sync, "request", return_value=io.BytesIO(expected)):
            sync.verify_mirror(i)
        for actual in (b"tamper!!!", b"short", b"far too long"):
            with patch.object(sync, "request", return_value=io.BytesIO(actual)):
                with self.assertRaises(sync.SyncError):
                    sync.verify_mirror(i)

    def test_api_protocol(self):
        i = sync.installers(release())[0]
        with patch.object(sync, "request", return_value=io.BytesIO(b'{"result":{"x_sf":{"default":"windows"}}}')) as request:
            sync.set_default(i, "secret")
            self.assertEqual(request.call_args.kwargs["method"], "PUT")
            self.assertEqual(request.call_args.kwargs["data"], b"default=windows&api_key=secret")
            self.assertTrue(request.call_args.args[0].endswith(i.path))
        with patch.object(sync, "request", return_value=io.BytesIO(b'{"error":"unauthorized"}')):
            with self.assertRaises(sync.SyncError):
                sync.set_default(i, "secret")

    def test_refusal_reports_its_cause(self):
        @contextmanager
        def refused(*args, **kwargs):
            yield io.BytesIO(b"")
            raise sync.SyncError("HTTP 401")

        with patch.object(sync, "request", refused):
            with self.assertRaisesRegex(sync.SyncError, "HTTP 401"):
                sync.set_default(sync.installers(release())[0], "secret")


if __name__ == "__main__":
    unittest.main()
