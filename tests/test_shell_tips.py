"""Tests for shell-tips.  Run with:  python3 -m unittest discover tests"""

import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from shell_tips import core  # noqa: E402
from shell_tips.cli import data_dirs  # noqa: E402
from shell_tips.system import LocalSystem, load_entries  # noqa: E402


def no_warn(message):
    raise AssertionError(message)


class CoreIsPure(unittest.TestCase):
    """core.py must not touch the system – that is system.py's job."""

    ALLOWED = {"__future__", "difflib", "re", "shlex", "dataclasses", "pathlib", "typing"}

    def test_imports(self):
        tree = ast.parse((ROOT / "shell_tips" / "core.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
                if node.module == "pathlib":
                    self.assertEqual({a.name for a in node.names}, {"PurePosixPath"})
            else:
                continue
            for name in names:
                self.assertIn(name.split(".")[0], self.ALLOWED, f"core.py imports {name}")


class SplitLine(unittest.TestCase):
    def test_sudo_and_redirect(self):
        (p,) = core.split_line("sudo -E echo hallo > /etc/x 2>/dev/null")
        self.assertTrue(p.sudo)
        self.assertEqual(p.words, ["echo", "hallo"])
        self.assertIn((">", "/etc/x"), p.redirects)

    def test_multiple_commands(self):
        parts = core.split_line("cd ordner && cat 'a b.txt' | grep x")
        self.assertEqual([p.name for p in parts], ["cd", "cat", "grep"])
        self.assertEqual(parts[1].args, ["a b.txt"])

    def test_unclosed_quote(self):
        self.assertEqual(core.split_line("echo 'kaputt")[0].name, "echo")

    def test_options(self):
        (p,) = core.split_line("rm -rf ordner")
        self.assertTrue(p.has_option("-r"))
        self.assertFalse(p.has_option("--recursive"))


class DataFile(unittest.TestCase):
    def test_parse(self):
        (e,) = core.parse("# c\n[Titel]\nkeywords = a b\nls -l   # lang\nhint = eins\nhint = zwei\n")
        self.assertEqual(e.title, "Titel")
        self.assertEqual(e.commands, [("ls -l", "lang")])
        self.assertEqual(e.values["hint"], "eins\nzwei")


class Search(unittest.TestCase):
    entries = load_entries("tasks.txt", data_dirs()[:1], no_warn)

    def first(self, query):
        found = core.search(query, self.entries)
        return found[0].title if found else None

    def test_examples(self):
        cases = {
            "zip entpacken": "ZIP-Datei entpacken",
            "wie entpacke ich eine tar.gz datei": "tar.gz / tar.xz entpacken",
            "festplatte voll": "Freien Speicherplatz anzeigen",
            "dateirechte": "Rechte anzeigen und verstehen",
            "instalieren": "Programm installieren",
            "prozess killen": "Programm beenden, das hängt",
        }
        for query, title in cases.items():
            with self.subTest(query=query):
                self.assertEqual(self.first(query), title)

    def test_nonsense(self):
        self.assertIsNone(self.first("xyzzy blubb"))
        self.assertIsNone(self.first("wie kann ich"))

    def test_help_about_shell_tips_is_findable(self):
        own = "shell-tips: Hilfe zu diesem Helfer"
        for query in ("shell-tips", "was kann shell-tips", "tipps"):
            with self.subTest(query=query):
                self.assertEqual(self.first(query), own)
        titles = [e.title for e in core.search("hilfe", self.entries)]
        self.assertIn(own, titles)
        self.assertIn("Hilfe zu einem Befehl", titles)
        self.assertNotIn(own, [e.title for e in core.search("computer ausschalten", self.entries)])


class SearchText(unittest.TestCase):
    s = core.Style(color=False)

    def test_bare_question_mark_points_to_help(self):
        for raw in ("", "  ", "?", "? ?"):
            with self.subTest(raw=raw):
                self.assertEqual(core.clean_query(raw), "")
        self.assertIn("shell-tips help", core.format_search(self.s, "", []))

    def test_help_lists_every_command(self):
        text = core.format_help(self.s, "/opt/st", "/home/u/.config/shell-tips", "9")
        for command in ("? stichworte", "shell-tips search", "shell-tips off", "shell-tips on",
                        "shell-tips check --status", "shell-tips greeting off", "shell-tips greeting on",
                        "NO_COLOR", "shell-tips help", "--help", "/opt/st/install.sh --uninstall"):
            with self.subTest(command=command):
                self.assertIn(command, text)

    def test_nothing_found_points_to_help(self):
        self.assertIn("Hilfe zu shell-tips", core.format_search(self.s, "xyzzy", []))


class FakeSystem:
    """In-memory System: dirs and files as sets of paths, everything relative to /home/u."""

    def __init__(self, dirs=(), files=(), readonly=(), root=False, apt=None, env=None, cwd="/home/u"):
        self.dirs = {"/", "/home", "/home/u", *dirs}
        self.files = set(files)
        self.readonly = set(readonly)
        self.root = root
        self.apt = apt  # dict: args tuple -> output, or None = no apt-cache
        self.vars = env or {}
        self.current = cwd

    def _abs(self, path):
        path = path if path.startswith("/") else f"{self.current}/{path}"
        return os.path.normpath(path)

    def expand(self, path):
        return "/home/u" + path[1:] if path.startswith("~") else path

    def exists(self, path):
        return self.is_dir(path) or self.is_file(path)

    def is_file(self, path):
        return self._abs(path) in self.files

    def is_dir(self, path):
        return self._abs(path) in self.dirs

    def list_dir(self, path):
        base = self._abs(path).rstrip("/") + "/"
        return [p[len(base):] for p in self.dirs | self.files if p.startswith(base) and "/" not in p[len(base):]]

    def writable(self, path):
        a = self._abs(path)
        return not any(a == r or a.startswith(r.rstrip("/") + "/") for r in self.readonly)

    def executable(self, path):
        return True

    def is_root(self):
        return self.root

    def cwd(self):
        return self.current

    def env(self, name):
        return self.vars.get(name)

    def apt_cache(self, *args):
        return None if self.apt is None else self.apt.get(args, "")


class ChecksWithFakeSystem(unittest.TestCase):
    def hints(self, line, system, status=1):
        return "\n".join(core.find_hints(line, status, system, [], no_warn))

    def test_sudo_redirect_into_system_file(self):
        fs = FakeSystem(dirs={"/etc"}, readonly={"/etc"})
        self.assertIn("sudo tee -a /etc/x", self.hints("sudo echo hi >> /etc/x", fs))
        self.assertEqual(self.hints("sudo echo hi >> /etc/x", FakeSystem(dirs={"/etc"}, root=True)), "")

    def test_apt_needs_sudo_unless_root(self):
        self.assertIn("sudo apt install htop", self.hints("apt install htop", FakeSystem(), 100))
        self.assertEqual(self.hints("apt install htop", FakeSystem(root=True), 100), "")

    def test_unknown_package(self):
        apt = {("policy", "htpo"): "htpo:\n  Candidate: (none)\n", ("pkgnames", "ht"): "htop httpie\n"}
        self.assertIn("Meintest du: `htop`", self.hints("sudo apt install htpo", FakeSystem(apt=apt), 100))
        self.assertEqual(self.hints("sudo apt install htpo", FakeSystem(apt=None), 100), "")

    def test_pip_in_venv(self):
        self.assertIn("pipx", self.hints("pip install requests", FakeSystem()))
        self.assertEqual(self.hints("pip install requests", FakeSystem(env={"VIRTUAL_ENV": "/v"})), "")

    def test_git_outside_repo(self):
        self.assertIn("git init", self.hints("git status", FakeSystem(dirs={"/home/u/p"}, cwd="/home/u/p")))
        repo = FakeSystem(dirs={"/home/u/p", "/home/u/.git"}, cwd="/home/u/p")
        self.assertEqual(self.hints("git status", repo), "")

    def test_tilde_typo(self):
        fs = FakeSystem(dirs={"/home/u/Downloads"})
        self.assertIn("cd ~/Downloads", self.hints("cd ~/downloads", fs))
        self.assertEqual(core.quote("~/Mein Ordner"), "~/'Mein Ordner'")


class ErrorHintsOnRealFilesystem(unittest.TestCase):
    rules = load_entries("errors.txt", data_dirs()[:1], no_warn)

    def setUp(self):
        self.old_cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        os.mkdir("Dokumente")
        os.mkdir("Mein Ordner")
        Path("notizen.txt").touch()
        Path("skript.sh").touch()

    def tearDown(self):
        os.chdir(self.old_cwd)
        self.tmp.cleanup()

    def hints(self, line, status=1):
        return "\n".join(core.find_hints(line, status, LocalSystem(), self.rules, no_warn))

    def test_cd(self):
        self.assertIn("cd Dokumente", self.hints("cd dokumente"))
        self.assertIn("'Mein Ordner'", self.hints("cd Mein Ordner"))
        self.assertIn("ist eine Datei", self.hints("cd notizen.txt"))

    def test_file_typo(self):
        self.assertIn("notizen.txt", self.hints("cat notizn.txt"))

    def test_directory_with_rm_and_cp(self):
        self.assertIn("rm -r", self.hints("rm Dokumente"))
        self.assertIn("cp -r", self.hints("cp Dokumente kopie"))
        self.assertEqual(self.hints("rm -r Dokumente"), "")

    def test_scripts(self):
        self.assertIn("chmod +x", self.hints("./skript.sh", 126))
        self.assertIn("./skript.sh", self.hints("skript.sh", 127))

    def test_simple_rules(self):
        self.assertIn("clear", self.hints("cls", 127))
        self.assertEqual(self.hints("cls", 1), "")  # only for "command not found"

    def test_no_hint_without_reason(self):
        self.assertEqual(self.hints("grep foo"), "")
        self.assertEqual(self.hints("cat gibtsnicht_und_nichts_aehnliches"), "")


if __name__ == "__main__":
    unittest.main()
