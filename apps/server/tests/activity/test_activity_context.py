import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))
sys.path.insert(0, str(SERVER.parents[1] / "plugins"))

from activity import context


def window(app, title="", *, pid=0, fullscreen=False):
    return SimpleNamespace(app=app, title=title, pid=pid, window_id="one", fullscreen=fullscreen)


class ActivityContextTests(unittest.TestCase):
    def setUp(self):
        self.resolver = context.ContextResolver()

    def test_common_editor_resolves_project_and_language_without_an_ide_extension(self):
        result = self.resolver.resolve(window("Code.exe", "main.py - widget - Visual Studio Code"), {})
        self.assertEqual((result["app"], result["app_id"], result["category"]), ("Visual Studio Code", "code", "development"))
        self.assertEqual((result["project"], result["language"], result["editor"]), ("widget", "Python", "Visual Studio Code"))
        self.assertFalse(result["file"])
        self.assertNotIn("main.py", str(result))

    def test_unknown_ide_reports_unknown(self):
        result = self.resolver.resolve(window("someapp", "private.py - Secret Project"), {})
        self.assertEqual(result["category"], "other")
        self.assertEqual(result["project"], "")
        self.assertEqual(result["language"], "")
        self.assertNotIn("Secret", str(result))

    def test_only_advanced_mode_with_explicit_file_history_records_basename(self):
        w = window("Cursor.exe", r"C:\Users\someone\main.ts - demo - Cursor")
        for config in ({"mode": "standard", "file_history": True}, {"mode": "advanced"}, {"mode": "advanced", "file_history": "false"}):
            self.assertEqual(self.resolver.resolve(w, config)["file"], "")
        result = self.resolver.resolve(w, {"mode": "advanced", "file_history": True})
        self.assertEqual(result["file"], "main.ts")
        self.assertNotIn("Users", str(result))
        result = self.resolver.resolve(w, {"mode": "essential", "file_history": True})
        self.assertEqual(result["language"], "")
        self.assertEqual(result["project"], "")

    def test_rules_and_exclusions(self):
        w = window("Chrome.exe", "Private tab")
        result = self.resolver.resolve(w, {"rules": ["chr*=Study", "chrome=wrong"]})
        self.assertEqual(result["category"], "study")
        self.assertIsNone(self.resolver.resolve(w, {"exclude_apps": ["Google Chrome"]}))
        self.assertIsNone(self.resolver.resolve(w, {"rules": [{"app": "chrome", "category": "gaming"}], "exclude_categories": ["GAM*"]}))
        self.assertIsNone(self.resolver.resolve(window("code", "index.js - secret - Visual Studio Code"),
                                              {"mode": "essential", "exclude_projects": ["sec*"]}))

    def test_fullscreen_is_not_a_game_but_manual_rules_work(self):
        win = window("LibreOffice", fullscreen=True)
        self.assertEqual(self.resolver.resolve(win, {})["game"], "")
        self.assertEqual(self.resolver.resolve(win, {"rules": ["libreoffice=gaming"]})["game"], "LibreOffice")
        self.assertFalse(self.resolver.resolve(window("steam", fullscreen=True), {})["game"])

    def test_bounded_git_resolution_and_branch_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            (root / ".git").mkdir(parents=True)
            head = root / ".git" / "HEAD"
            head.write_text("ref: refs/heads/main\n", encoding="utf-8")
            (root / "sub").mkdir()
            (root / "sub" / "app.ts").touch()
            w = window("zed", f"{root / 'sub' / 'app.ts'} - Zed")
            first = self.resolver.resolve(w, {})
            self.assertEqual((first["project"], first["branch"], first["language"]), ("project", "main", "TypeScript"))
            head.write_text("ref: refs/heads/feature/dark-mode\n", encoding="utf-8")
            self.assertEqual(self.resolver.resolve(w, {})["branch"], "feature/dark-mode")
            self.assertNotIn(tmp, str(first))

    def test_steam_manifest_identifies_game_and_uses_stable_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp) / "steamapps"
            game = library / "common" / "UnusualGame"
            game.mkdir(parents=True)
            (library / "appmanifest_42.acf").write_text('"AppState" { "appid" "42" "name" "Unusual Game" "installdir" "UnusualGame" }', encoding="utf-8")
            with patch.object(self.resolver, "_process", return_value=(str(game / "binary"), "")):
                result = self.resolver.resolve(window("binary", pid=42), {})
            self.assertEqual((result["game"], result["app_id"], result["category"]), ("Unusual Game", "steam:42", "gaming"))
            self.assertNotIn(tmp, str(result))

    def test_public_workspace_title_does_not_import_full_home_path(self):
        result = self.resolver.resolve(window("code", "settings.json - /home/person/secret - Visual Studio Code"), {})
        self.assertEqual(result["project"], "secret")
        self.assertNotIn("/home", str(result))

    def test_editor_families_and_generic_opt_in(self):
        for app, title, editor, language in (
            ("pycharm64", "metronome – src/beat.py", "PyCharm", "Python"),
            ("devenv", "instrument - app.cpp - Microsoft Visual Studio", "Visual Studio", "C++"),
            ("xcode", "music - Player.swift", "Xcode", "Swift"),
            ("Notepad++.exe", "main.rs - Notepad++", "Notepad++", "Rust"),
            ("kitty", "nvim index.js", "Neovim", "JavaScript"),
            ("godot", "Bento - Godot", "Godot", ""),
        ):
            with self.subTest(app=app):
                result = self.resolver.resolve(window(app, title), {})
                self.assertEqual((result["category"], result["editor"], result["language"]), ("development", editor, language))
        generic = self.resolver.resolve(window("SomeEditor", "shell.sh"), {"rules": ["someeditor=development"]})
        self.assertEqual((generic["editor"], generic["project"], generic["language"]), ("SomeEditor", "", "Shell"))
        terminal = self.resolver.resolve(window("kitty", "Untrusted title ending in app.py"), {})
        self.assertEqual((terminal["category"], terminal["language"], terminal["file"]), ("system", "", ""))

    def test_local_gog_and_xbox_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for platform, slug, name, marker, content in (
                ("GOG Games", "gog:10", "Ten", "goggame-10.info", '{"gameId":10,"name":"Ten"}'),
                ("XboxGames", "xbox:fictional.ten", "Ten", "Content/MicrosoftGame.config",
                 '<Game><Identity Name="Fictional.Ten"/><ShellVisuals DisplayName="Ten"/></Game>'),
                ("Battle.net", "battle.net:d3", "Diablo III", ".build.info", "Active!DEC:1|Product!STRING:0\n1|d3\n"),
            ):
                with self.subTest(platform=platform):
                    folder = root / platform / "Folder"
                    path = folder / marker
                    path.parent.mkdir(parents=True)
                    path.write_text(content, encoding="utf-8")
                    with patch.object(self.resolver, "_process", return_value=(str(folder / "Content" / "Game.exe"), "")):
                        self.resolver.clear()
                        result = self.resolver.resolve(window("Game.exe", pid=42), {})
                        self.assertEqual((result["app_id"], result["game"]), (slug, name))

    def test_bounded_metadata_caches(self):
        with patch("activity.context.psutil.Process") as process:
            process.return_value.exe.return_value = os.path.join("missing", "unknown")
            for pid in range(1, context.PROCESS_LIMIT * 2):
                self.resolver.resolve(window("unknown", pid=pid), {})
        self.assertLessEqual(len(self.resolver.processes), context.PROCESS_LIMIT)

    def seen(self, executable, title="", config=None):
        with patch("activity.context.psutil.Process") as process:
            process.return_value.exe.return_value = str(executable)
            process.return_value.cwd.return_value = ""
            return self.resolver.resolve(window(Path(executable).name, title, pid=7), config or {})

    def test_games_the_launchers_list_and_games_nobody_lists(self):
        folder = Path(tempfile.gettempdir()) / "Games" / "Sample Quest"
        self.resolver.library = {context._prefix(folder): ("ubisoft:12", "Sample Quest")}
        found = self.seen(folder / "bin" / "quest_x64.exe")
        self.assertEqual((found["app"], found["category"], found["game"]), ("Sample Quest", "gaming", "Sample Quest"))
        found = self.seen(folder.parent / "Other" / "Runner-Win64-Shipping.exe")
        self.assertEqual((found["category"], found["game"]), ("gaming", "Runner"))
        with patch.object(context.ContextResolver, "_windows_games", return_value={context._prefix(folder.parent / "solo.exe")}), \
                patch.object(context.sys, "platform", "win32"):
            self.assertEqual(self.seen(folder.parent / "solo.exe")["game"], "solo")
        self.assertEqual(self.seen(folder.parent / "notes.exe")["game"], "")

    def test_minecraft_java_is_a_game_and_other_java_is_not(self):
        folder = Path(tempfile.gettempdir())
        self.assertEqual(self.seen(folder / "java-runtime-gamma" / "bin" / "javaw.exe")["game"], "Minecraft")
        self.assertEqual(self.seen(folder / "jdk" / "javaw.exe", "Minecraft 1.21")["game"], "Minecraft")
        self.assertEqual(self.seen(folder / "jdk" / "java.exe", "Ledger")["game"], "")

    def test_worktree_counts_as_its_repository_and_home_has_no_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, tree = Path(tmp) / "sample", Path(tmp) / "wt-fix"
            (repo / ".git" / "worktrees" / "wt-fix").mkdir(parents=True)
            tree.mkdir()
            (tree / ".git").write_text(f"gitdir: {repo / '.git' / 'worktrees' / 'wt-fix'}\n", "utf-8")
            name, names = self.resolver.place(str(tree))
            self.assertEqual(name, "sample")
            self.assertIn("sample", names)
        for home in (r"C:\Users\someone", "/home/someone", "/root", "/mnt/c/Users/someone"):
            self.assertEqual(self.resolver.place(home)[0], "", home)
        self.assertEqual(self.resolver.place("/srv/remote/site")[0], "site")

    def test_dont_count_covers_sites_titles_projects_and_old_lists(self):
        def kept(app, title, *values, **config):
            return self.resolver.resolve(window(app, title), {"exclude": [{"value": v, "label": v} for v in values], **config}) is not None

        self.assertFalse(kept("firefox", "Sample video - YouTube - Mozilla Firefox", "site:YouTube"))
        self.assertTrue(kept("firefox", "Sample page - Mozilla Firefox", "site:YouTube"))
        self.assertTrue(kept("Code.exe", "youtube.py - demo - Visual Studio Code", "site:YouTube"))
        self.assertFalse(kept("Code.exe", "main.py - Work-api - Visual Studio Code", "Work-*"))
        self.assertTrue(kept("Code.exe", "main.py - api - Visual Studio Code", "Work-*"))
        self.assertFalse(kept("Code.exe", "main.py - Work-api - Visual Studio Code", exclude_projects="Work-*"))
        self.assertFalse(kept("discord", "", "category:communication"))
        self.assertFalse(kept("firefox", "", exclude_apps="Firefox\nSlack"))
        for name, saved in (("Game [Demo]", "Game [Demo]"), ("Day/night quest", "night quest")):
            rules = context.Exclusions({"exclude": [{"value": f"app:{saved}", "label": saved}]})
            self.assertTrue(rules.app("steam:1", name), name)
            self.assertFalse(rules.app("steam:2", "Other"))

    def test_dont_count_survives_suffixes_counters_and_rarer_browsers(self):
        def kept(app, title, value, **config):
            return self.resolver.resolve(window(app, title), {"exclude": [value], **config}) is not None

        for suffix in (" (Workspace)", " [WSL: Ubuntu]", " [SSH: far-host]", " (Workspace) [Dev Container: Python 3]", " (Espace de travail)"):
            self.assertFalse(kept("Code.exe", f"a.py - Secret{suffix} - Visual Studio Code", "project:Secret"), suffix)
        self.assertEqual(self.resolver.resolve(window("Code.exe", "a.py - demo (2) - Visual Studio Code"), {})["project"], "demo (2)")
        for app, more in (("zen", {}), ("librewolf", {}), ("oddbrowser", {"rules": ["oddbrowser=navigation"]}), ("chrome", {"rules": ["chrome=work"]})):
            self.assertFalse(kept(app, "Sample - YouTube - Browser", "site:YouTube", **more), app)
        self.assertFalse(kept("chrome", "(3) YouTube - Google Chrome", "YouTube"))
        self.assertFalse(kept("discord", "", "App:Discord"))

    def test_a_sleeping_network_drive_never_holds_the_caller(self):
        looked = threading.Event()

        def slow(folder, file):
            looked.wait(10)
            return "repository", ("repository",)

        with patch.object(context, "_mapped", lambda path: path.startswith("Z:")), patch.object(self.resolver, "_place", slow):
            self.assertEqual(self.resolver.place("Z:/work/site/web"), ("web", ("Z:/work/site/web", "work", "site", "web")))
            looked.set()
            for _ in range(100):
                if self.resolver.place("Z:/work/site/web")[0] == "repository":
                    break
                time.sleep(.05)
            self.assertEqual(self.resolver.place("Z:/work/site/web")[0], "repository")

    def test_a_folder_on_another_pc_is_never_opened(self):
        with patch.object(Path, "is_dir", side_effect=AssertionError("opened")):
            for folder in ("//host/share", "\\\\host\\share", "/\\host\\share", "/??/UNC/host/share"):
                self.assertIsNone(context._path(folder))


if __name__ == "__main__":
    unittest.main()
