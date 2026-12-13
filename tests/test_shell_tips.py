# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Tests for shell-tips, in both languages.  Run with:  python3 -m unittest discover tests"""

import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import i18n  # noqa: E402
from shell_tips import cli, core  # noqa: E402
from shell_tips.system import LocalSystem, load_entries, load_translation  # noqa: E402

DATA = ROOT / "data"
GERMAN = i18n.translations(ROOT / "po" / "de.po")


def no_warn(message):
    raise AssertionError(message)


def use_language(lang):
    """Install the translation like cli.setup_language, but straight from po/<lang>.po."""
    core.set_translation(str if lang == "en" else lambda text: GERMAN.get(text, text))


def tasks(lang):
    """The knowledge base as the program loads it: chosen language, searchable in both."""
    primary = load_entries("tasks.txt", [DATA / lang], no_warn)
    secondary = load_entries("tasks.txt", [DATA / core.other_language(lang)], no_warn)
    return core.merge_languages(primary, secondary)


class InGerman(unittest.TestCase):
    """Tests whose texts are checked in German."""

    def setUp(self):
        use_language("de")

    def tearDown(self):
        use_language("en")


class CoreIsPure(unittest.TestCase):
    """core.py must not touch the system – that is system.py's job."""

    ALLOWED = {"__future__", "difflib", "re", "shlex", "textwrap", "dataclasses", "pathlib", "typing"}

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


class Language(unittest.TestCase):
    def test_setting_wins(self):
        self.assertEqual(core.choose_language("de", ["en_US.UTF-8"]), "de")
        self.assertEqual(core.choose_language("en", ["de_DE.UTF-8"]), "en")

    def test_system_language(self):
        self.assertEqual(core.choose_language("system", [None, None, None, "de_DE.UTF-8"]), "de")
        self.assertEqual(core.choose_language("system", ["en:en_GB.UTF-8", None, None, "de_DE.UTF-8"]), "en")
        self.assertEqual(core.choose_language("system", ["fr_FR:de_DE", None]), "de")  # first supported one
        self.assertEqual(core.choose_language("system", ["fr_FR.UTF-8", "C"]), "en")  # nothing fits: English
        # like gettext: the first non-empty variable decides, C/POSIX means English
        self.assertEqual(core.choose_language("system", [None, "C.UTF-8", None, "de_DE.UTF-8"]), "en")
        self.assertEqual(core.choose_language("system", [None, None, "C", "de_DE"]), "en")
        self.assertEqual(core.choose_language("system", ["fr_FR", None, None, "de_DE"]), "en")
        self.assertEqual(core.choose_language("system", ["de:en", "C", None, None]), "en")
        self.assertEqual(core.choose_language("kaputt", []), "en")

    def test_other_language(self):
        self.assertEqual(core.other_language("de"), "en")
        self.assertEqual(core.other_language("en"), "de")


class Translations(unittest.TestCase):
    def tearDown(self):
        use_language("en")

    def test_every_text_is_translated(self):
        missing = [e["msgid"] for e in i18n.extract() if e["msgid"] not in GERMAN]
        self.assertEqual(missing, [])

    def test_compiled_catalog_is_used(self):
        # Round trip through the built-in .mo writer and Python's gettext, as installed.
        with tempfile.TemporaryDirectory() as tmp:
            _header, entries = i18n.parse_po(ROOT / "po" / "de.po")
            i18n.write_mo(Path(tmp) / "shell_tips/locale/de/LC_MESSAGES/shell-tips.mo",
                          "Content-Type: text/plain; charset=UTF-8\n", entries)
            translate = load_translation(Path(tmp), "de")
        self.assertEqual(translate("Switches"), "Schalter")
        self.assertEqual(translate("💡 Tip:"), "💡 Tipp:")
        self.assertEqual(translate("not a known text"), "not a known text")
        self.assertIs(load_translation(Path(tmp), "en"), str)

    def test_greeting_in_both_languages(self):
        s = core.Style(color=False)
        self.assertIn("shell-tips is running", cli.greeting_line(s))
        self.assertIn("Ctrl+Space", cli.greeting_line(s))
        use_language("de")
        self.assertIn("shell-tips läuft", cli.greeting_line(s))
        self.assertIn("Strg+Leertaste", cli.greeting_line(s))


class KnowledgeBase(unittest.TestCase):
    """data/de and data/en hold the same entries, linked by id, in the same order."""

    def ids(self, lang, name):
        entries = load_entries(name, [DATA / lang], no_warn)
        return [e.values.get("id") for e in entries]

    def test_tasks_match(self):
        de, en = self.ids("de", "tasks.txt"), self.ids("en", "tasks.txt")
        self.assertNotIn(None, de, "every task needs an id")
        self.assertEqual(len(set(de)), len(de), "ids must be unique")
        self.assertEqual(de, en)

    def test_same_commands(self):
        for name in ("tasks.txt", "errors.txt"):
            de = load_entries(name, [DATA / "de"], no_warn)
            en = load_entries(name, [DATA / "en"], no_warn)
            self.assertEqual(len(de), len(en), name)
            for a, b in zip(de, en):
                with self.subTest(file=name, entry=b.title):
                    self.assertEqual(len(a.commands), len(b.commands))
                    for key in ("command", "status"):
                        self.assertEqual(a.values.get(key), b.values.get(key))

    def test_merge_keeps_entries_of_one_language(self):
        de = core.parse("[Eins]\nid = one\nkeywords = eins\n[Nur deutsch]\nid = de-only\n")
        en = core.parse("[One]\nid = one\nkeywords = first\n[Only English]\nid = en-only\n")
        merged = core.merge_languages(de, en)
        self.assertEqual([e.title for e in merged], ["Eins", "Nur deutsch", "Only English"])
        self.assertIn("first", merged[0].search_text)


class Search(unittest.TestCase):
    entries = tasks("de")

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

    def test_english_words_find_german_entries(self):
        self.assertEqual(self.first("extract zip"), "ZIP-Datei entpacken")
        self.assertEqual(self.first("free disk space"), "Freien Speicherplatz anzeigen")


class SearchInEnglish(unittest.TestCase):
    entries = tasks("en")

    def first(self, query):
        found = core.search(query, self.entries)
        return found[0].title if found else None

    def test_examples(self):
        cases = {
            "extract zip": "Extract a ZIP file",
            "how do i extract a tar.gz file": "Extract tar.gz / tar.xz",
            "disk full": "Show free disk space",
            "file permissions": "Show and understand permissions",
            "installing a program": "Install a program",
            "kill process": "Stop a program that hangs",
        }
        for query, title in cases.items():
            with self.subTest(query=query):
                self.assertEqual(self.first(query), title)

    def test_german_words_find_english_entries(self):
        self.assertEqual(self.first("zip entpacken"), "Extract a ZIP file")
        self.assertEqual(self.first("festplatte voll"), "Show free disk space")

    def test_nonsense(self):
        self.assertIsNone(self.first("xyzzy blubb"))
        self.assertIsNone(self.first("how can i"))

    def test_help_about_shell_tips_is_findable(self):
        self.assertEqual(self.first("shell-tips"), "shell-tips: help for this helper")


class SearchText(unittest.TestCase):
    s = core.Style(color=False)
    COMMANDS = ("shell-tips search", "shell-tips off", "shell-tips on", "shell-tips check --status",
                "shell-tips language de|en|system", "shell-tips greeting off", "shell-tips greeting on",
                "NO_COLOR", "shell-tips help", "--help", "/opt/st/install.sh --uninstall")

    def tearDown(self):
        use_language("en")

    def help(self, lang, setting):
        return core.format_help(self.s, "/opt/st", "/home/u/.config/shell-tips", "9", lang, setting)

    def test_bare_question_mark_points_to_help(self):
        for raw in ("", "  ", "?", "? ?"):
            with self.subTest(raw=raw):
                self.assertEqual(core.clean_query(raw), "")
        self.assertIn("shell-tips help", core.format_search(self.s, "", []))
        self.assertIn("? extract zip", core.format_search(self.s, "", []))

    def test_help_lists_every_command(self):
        text = self.help("en", "system")
        for command in ("? keywords", "Ctrl+Space", "/opt/st/data/en", *self.COMMANDS):
            with self.subTest(command=command):
                self.assertIn(command, text)
        self.assertIn("system language = English", text)

    def test_help_in_german(self):
        use_language("de")
        text = self.help("de", "de")
        for command in ("? stichwörter", "Strg+Leertaste", "Sprache (jetzt: Deutsch)", "/opt/st/data/de",
                        *self.COMMANDS):
            with self.subTest(command=command):
                self.assertIn(command, text)

    def test_nothing_found_points_to_help(self):
        self.assertIn("help for shell-tips", core.format_search(self.s, "xyzzy", []))
        use_language("de")
        self.assertIn("Hilfe zu shell-tips", core.format_search(self.s, "xyzzy", []))


class FakeSystem:
    """In-memory System: dirs and files as sets of paths, everything relative to /home/u."""

    def __init__(self, dirs=(), files=(), readonly=(), root=False, apt=None, env=None, cwd="/home/u",
                 commands=(), manuals=None, apropos_out=""):
        self.dirs = {"/", "/home", "/home/u", *dirs}
        self.files = set(files)
        self.readonly = set(readonly)
        self.root = root
        self.apt = apt  # dict: args tuple -> output, or None = no apt-cache
        self.vars = env or {}
        self.current = cwd
        self.commands = set(commands)
        self.manuals = manuals or {}  # name -> (text, language of the page)
        self.apropos_out = apropos_out  # text, or {lang: text}
        self.apropos_calls = []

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

    def is_command(self, name):
        return name in self.commands

    def manual(self, name, lang):
        found = self.manuals.get(name)
        return found if found and found[1] == lang else None

    def has_manuals(self, lang):
        return True

    def apropos(self, words, lang):
        self.apropos_calls.append((words, lang))
        if isinstance(self.apropos_out, dict):
            return self.apropos_out.get(lang, "")
        return self.apropos_out


class ChecksWithFakeSystem(InGerman):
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

    def test_english(self):
        use_language("en")
        apt = {("policy", "htpo"): "htpo:\n  Candidate: (none)\n", ("pkgnames", "ht"): "htop httpie\n"}
        self.assertIn("Did you mean: `htop`", self.hints("sudo apt install htpo", FakeSystem(apt=apt), 100))
        self.assertIn("needs admin rights", self.hints("apt install htop", FakeSystem(), 100))


# Small copies of how `man -P cat` renders pages (groff, mandoc/ssh style, apt style).
TAR_PAGE = """TAR(1)                    Handbuch zu GNU TAR                    TAR(1)

BEZEICHNUNG
       tar - ein Archivierungswerkzeug

ÜBERSICHT
   Traditioneller Aufruf
       tar {A|c|d|r|t|u|x}[GnSkUWOmpsMBiajJzZhPlRvwo] [ARG …]

OPTIONEN
   Betriebsmodus
       -c, --create
              erstellt ein neues Archiv. Argumente sind die Namen der Dateien.

              Zweiter Absatz, der nicht gezeigt wird.

       -x, --extract, --get
              entpackt Dateien aus einem
              Archiv.

   Kompressionsoptionen
       -f, --file=ARCHIV
              verwendet Archivdatei oder Geräte-ARCHIV.

       -z, --gzip, --gunzip, --ungzip
              filtert das Archiv mit gzip(1).

       --occurrence[=N]
              verarbeitet nur jedes N-te Vorkommen.

       -v     ausführlich.

       --help zeigt eine Hilfe.

SIEHE AUCH
       gzip(1)

TAR                              11. Juli 2022                          TAR(1)
"""

SSH_PAGE = """SSH(1)                    Allgemeine Befehle                    SSH(1)

BEZEICHNUNG
       ssh — OpenSSH-Client zur Anmeldung in der Ferne

BESCHREIBUNG
       Folgende Optionen stehen zur Verfügung:

       -4      Erzwingt IPv4.

       -K      Aktiviert GSSAPI.

       -L [Anbindeadresse:]Port:Rechner:Rechnerport
       -L lokales_Socket:Rechner
               Leitet Verbindungen weiter.

       -p Port
               Port beim fernen Rechner.

Debian                            2024                              SSH(1)
"""

APT_PAGE = """APT(8)                              APT                              APT(8)

BEZEICHNUNG
       apt - Befehlszeilenschnittstelle

OPTIONEN
       -h, --help
           eine kurze Aufrufzusammenfassung zeigen

       -c, --config-file
           Konfigurationsdatei angeben

APT 3.0                           2025                              APT(8)
"""


class ManPages(unittest.TestCase):
    tar = core.parse_manpage(TAR_PAGE, "tar", "de")

    def option(self, page, flag):
        o = page.find(flag)
        self.assertIsNotNone(o, flag)
        return o

    def test_header(self):
        self.assertEqual(self.tar.summary, "ein Archivierungswerkzeug")
        self.assertTrue(self.tar.synopsis.startswith("tar {A|c|"))
        self.assertEqual(core.parse_manpage(SSH_PAGE, "ssh", "de").summary, "OpenSSH-Client zur Anmeldung in der Ferne")

    def test_options_and_groups(self):
        self.assertEqual([o.flags[0] for o in self.tar.options], ["-c", "-x", "-f", "-z", "--occurrence", "-v", "--help"])
        self.assertEqual(self.option(self.tar, "-c").group, "Betriebsmodus")
        self.assertEqual(self.option(self.tar, "-z").group, "Kompressionsoptionen")
        self.assertEqual(self.option(self.tar, "-x").full(), "entpackt Dateien aus einem Archiv.")
        self.assertEqual(self.option(self.tar, "-c").short(), "erstellt ein neues Archiv.")
        self.assertEqual(self.option(self.tar, "-v").full(), "ausführlich.")
        self.assertEqual(self.option(self.tar, "--help").full(), "zeigt eine Hilfe.")

    def test_arguments(self):
        self.assertTrue(self.option(self.tar, "-f").takes_arg)
        self.assertFalse(self.option(self.tar, "-z").takes_arg)
        self.assertFalse(self.option(self.tar, "--occurrence").takes_arg)  # [=N] is optional

    def test_ssh_style(self):
        ssh = core.parse_manpage(SSH_PAGE, "ssh", "de")
        self.assertEqual(self.option(ssh, "-4").full(), "Erzwingt IPv4.")
        self.assertEqual(self.option(ssh, "-K").full(), "Aktiviert GSSAPI.")
        self.assertEqual(len(self.option(ssh, "-L").tags), 2)
        self.assertTrue(self.option(ssh, "-p").takes_arg)

    def test_apt_style(self):
        apt = core.parse_manpage(APT_PAGE, "apt", "de")
        self.assertEqual(self.option(apt, "--help").flags, ["-h", "--help"])
        self.assertEqual(self.option(apt, "-c").full(), "Konfigurationsdatei angeben")

    def test_options_described_in_sentences(self):
        text = ("CRONTAB(1)    x    CRONTAB(1)\n\nBESCHREIBUNG\n"
                "       Falls die Option -u angegeben ist, bezeichnet sie den Benutzer.\n\n"
                "       Mit der Option -l wird die Crontab angezeigt.\n\nx   2024   CRONTAB(1)\n")
        page = core.parse_manpage(text, "crontab", "de")
        self.assertEqual([o.flags for o in page.options], [["-u"], ["-l"]])
        self.assertEqual(page.find("-l").full(), "Mit der Option -l wird die Crontab angezeigt.")

    def explained(self, *args, command="tar"):
        return [(u.typed, u.option.flags[0] if u.option else None) for u in core.explain_args(self.tar, list(args), command)]

    def test_explain_bundled_short_options(self):
        self.assertEqual(self.explained("-xzf", "a.tar.gz", "ziel/"),
                         [("-x", "-x"), ("-z", "-z"), ("-f a.tar.gz", "-f")])
        self.assertEqual(self.explained("-xfa.tar"), [("-x", "-x"), ("-f a.tar", "-f")])
        self.assertEqual(self.explained("xzf", "a.tar.gz"), [("-x", "-x"), ("-z", "-z"), ("-f a.tar.gz", "-f")])

    def test_explain_long_options(self):
        self.assertEqual(self.explained("--file=a.tar", "--extract"), [("--file=a.tar", "-f"), ("--extract", "-x")])
        self.assertEqual(self.explained("--file", "a.tar"), [("--file a.tar", "-f")])
        self.assertEqual(self.explained("--ext"), [("--ext", "-x")])  # unique abbreviation
        self.assertEqual(self.explained("-q", "--gibtsnicht"), [("-q", None), ("--gibtsnicht", None)])
        self.assertEqual(self.explained("--", "-x"), [])

    def test_when_to_explain(self):
        fs = FakeSystem(commands={"tar", "ls", "zip"})
        def wants(line):
            return core.wants_explanation(core.split_line(line)[0], fs)
        self.assertTrue(wants("tar"))
        self.assertTrue(wants("ls -la"))
        self.assertTrue(wants("tar xzf a.tar.gz"))
        self.assertFalse(wants("zip entpacken"))
        self.assertFalse(wants("speicherplatz"))

    def test_subcommand_pages(self):
        (p,) = core.split_line("git commit -m x")
        self.assertEqual(core.page_candidates(p), [("git-commit", 2), ("git", 1)])
        (p,) = core.split_line("ls -la")
        self.assertEqual(core.page_candidates(p), [("ls", 1)])


class Apropos(unittest.TestCase):
    OUT = """tzselect (1)         - Zeitzonen betrachten
tzselect (8)         - Auswahl der Zeitzone
chfn (1)             - ändert den vollständigen Namen
passwd (1)           - ändert das Passwort
passwd (5)           - die Passwortdatei
"""

    def test_rare_words_win(self):
        found = core.parse_apropos(self.OUT, ["zeitzon", "änder"])
        self.assertEqual([x.name for x in found], ["tzselect"])

    def test_only_commands(self):
        self.assertEqual([x.name for x in core.parse_apropos(self.OUT)], ["tzselect", "chfn", "passwd"])

    def test_words(self):
        self.assertEqual(core.apropos_words("wie kann ich partitionen formatieren?"), ["partitio", "formati"])  # stems match as part of a word


class Answer(InGerman):
    s = core.Style(color=False)
    tasks = core.parse("[ZIP-Datei entpacken]\nkeywords = zip entpacken\nunzip datei.zip\n"
                       "[Archiv packen]\nkeywords = tar archiv packen\ntar -czf a.tar.gz ordner/\n")

    def ask(self, query, lang="de", **kw):
        kw.setdefault("manuals", {"tar": (TAR_PAGE, "de")})
        fs = FakeSystem(commands={"tar", "zip"}, **kw)
        return core.answer(self.s, query, self.tasks, fs, 100, lang), fs

    def test_explains_used_options(self):
        (text, code), _ = self.ask("tar -xzf a.tar.gz")
        self.assertEqual(code, 0)
        self.assertIn("-f a.tar.gz   auch: --file", text)
        self.assertIn("filtert das Archiv mit gzip(1).", text)
        self.assertNotIn("--create", text)

    def test_lists_all_options_and_related_tasks(self):
        (text, _), _ = self.ask("tar")
        self.assertIn("Betriebsmodus", text)
        self.assertIn("-c, --create", text)
        self.assertIn("Passende Anleitungen: ? Archiv packen", text)
        self.assertIn("man -L de tar", text)

    def test_english_page_is_marked(self):
        (text, _), _ = self.ask("tar", manuals={"tar": (TAR_PAGE, "en")})
        self.assertIn("nur eine englische Handbuchseite", text)
        self.assertIn("man -L en tar", text)

    def test_english_answer_falls_back_to_german_page(self):
        use_language("en")
        (text, _), _ = self.ask("tar -xzf a.tar.gz", lang="en")
        self.assertIn("There is only a German man page", text)
        self.assertIn("-f a.tar.gz   also: --file", text)
        self.assertIn("man -L de tar", text)

    def test_task_search_unchanged(self):
        (text, code), fs = self.ask("zip entpacken")
        self.assertIn("ZIP-Datei entpacken", text)
        self.assertEqual(fs.apropos_calls, [])  # every word found, no need to ask apropos

    def test_apropos_when_nothing_fits(self):
        (text, code), _ = self.ask("ostern", apropos_out="ncal (1)             - Datum von Ostern anzeigen.\n")
        self.assertEqual(code, 0)
        self.assertIn("ncal", text)
        (text, code), _ = self.ask("xyzzy")
        self.assertEqual(code, 1)

    def test_apropos_tries_the_other_language(self):
        out = {"de": "", "en": "ncal (1)             - displays a calendar and the date of Easter\n"}
        (text, code), fs = self.ask("easter", apropos_out=out)
        self.assertIn("ncal", text)
        self.assertEqual([lang for _words, lang in fs.apropos_calls], ["de", "en"])


class Picker(unittest.TestCase):
    tar = core.parse_manpage(TAR_PAGE, "tar", "de")

    def test_line_context(self):
        self.assertEqual(core.line_context("", 0).mode, "commands")
        self.assertEqual(core.line_context("ent", 3).word, "ent")
        self.assertEqual(core.line_context("ls -l | gr", 10).word, "gr")
        self.assertEqual(core.line_context("ls -l | ", 8).mode, "commands")
        self.assertEqual(core.line_context("sudo ", 5).mode, "commands")
        ctx = core.line_context("tar -x ", 7)
        self.assertEqual((ctx.mode, ctx.part.name), ("options", "tar"))
        self.assertEqual(core.line_context("tar -x datei", 4).part.words, ["tar"])  # only up to the cursor

    def test_editing_the_line(self):
        self.assertEqual(core.insert_at("tar -x", 6, "-z"), ("tar -x -z ", 10))
        self.assertEqual(core.insert_at("tar  a.tar", 4, "-z"), ("tar -z a.tar", 7))
        self.assertEqual(core.replace_word("ls | gr", 7, "gr", "grep "), ("ls | grep ", 10))

    def test_option_text(self):
        items = {i.option.flags[0]: i for i in core.option_items(self.tar)}
        self.assertEqual(core.option_text(items["-f"], "mein archiv.tar"), "-f 'mein archiv.tar'")
        self.assertEqual(core.option_text(items["-z"]), "-z")
        self.assertEqual(core.option_text(items["--occurrence"], "2"), "--occurrence=2")

    def test_present_flags(self):
        (p,) = core.split_line("tar -xf a.tar")
        self.assertEqual(core.present_flags(self.tar, p, 1), {"-x", "--extract", "--get", "-f", "--file"})

    def test_filter_options(self):
        items = core.option_items(self.tar)
        self.assertEqual(core.filter_items(items, "gzip")[0].option.flags[0], "-z")
        self.assertEqual(core.filter_items(items, "kompression")[0].option.flags[0], "-f")  # by group
        self.assertEqual(core.filter_items(items, "entpackt archiv")[0].option.flags[0], "-x")
        self.assertEqual(len(core.filter_items(items, "")), len(items))
        self.assertEqual(core.filter_items(items, "xyzzy"), [])

    def test_filter_commands_and_examples(self):
        tasks = core.parse("[ZIP-Datei entpacken]\nkeywords = zip entpacken\nunzip datei.zip   # ins aktuelle Verzeichnis\n")
        items = core.command_items(tasks, [core.Suggestion("unzip", "Dateien aus ZIP-Archiven auspacken"),
                                           core.Suggestion("ls", "Verzeichnisinhalte auflisten")])
        self.assertEqual([i.kind for i in items], ["example", "command", "command"])
        self.assertEqual(core.filter_items(items, "unz")[0].kind, "command")  # typing a name: the command first
        self.assertEqual(core.filter_items(items, "entpacken")[0].label, "unzip datei.zip")
        self.assertEqual([i.label for i in core.filter_items(items, "verzeichnis auflisten")], ["ls"])


class ErrorHintsOnRealFilesystem(InGerman):
    rules = load_entries("errors.txt", [DATA / "de"], no_warn)

    def setUp(self):
        super().setUp()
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
        super().tearDown()

    def hints(self, line, status=1, rules=None):
        return "\n".join(core.find_hints(line, status, LocalSystem(), rules or self.rules, no_warn))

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

    def test_english(self):
        use_language("en")
        self.assertIn("is a file, not a folder", self.hints("cd notizen.txt"))
        self.assertIn("'Mein Ordner'", self.hints("cd Mein Ordner"))
        rules = load_entries("errors.txt", [DATA / "en"], no_warn)
        self.assertIn("clear", self.hints("cls", 127, rules))


if __name__ == "__main__":
    unittest.main()
