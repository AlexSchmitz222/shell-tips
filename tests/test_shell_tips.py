"""Tests for shell-tips.  Run with:  python3 -m unittest discover tests"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import shell_tips as tipp  # noqa: E402


class SplitLine(unittest.TestCase):
    def test_sudo_and_redirect(self):
        (p,) = tipp.split_line("sudo -E echo hallo > /etc/x 2>/dev/null")
        self.assertTrue(p.sudo)
        self.assertEqual(p.words, ["echo", "hallo"])
        self.assertIn((">", "/etc/x"), p.redirects)

    def test_multiple_commands(self):
        parts = tipp.split_line("cd ordner && cat 'a b.txt' | grep x")
        self.assertEqual([p.name for p in parts], ["cd", "cat", "grep"])
        self.assertEqual(parts[1].args, ["a b.txt"])

    def test_unclosed_quote(self):
        self.assertEqual(tipp.split_line("echo 'kaputt")[0].name, "echo")

    def test_options(self):
        (p,) = tipp.split_line("rm -rf ordner")
        self.assertTrue(p.has_option("-r"))
        self.assertFalse(p.has_option("--recursive"))


class Search(unittest.TestCase):
    entries = tipp.load("tasks.txt")

    def first(self, query):
        found = tipp.search(query, self.entries)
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


class ErrorHints(unittest.TestCase):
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
        return "\n".join(tipp.find_hints(line, status))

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

    @unittest.skipIf(os.geteuid() == 0, "root has no permission problems")
    def test_sudo(self):
        self.assertIn("sudo apt install htop", self.hints("apt install htop", 100))
        self.assertIn("sudo tee /etc/x", self.hints("sudo echo hi > /etc/x"))

    def test_simple_rules(self):
        self.assertIn("clear", self.hints("cls", 127))
        self.assertEqual(self.hints("cls", 1), "")  # only for "command not found"

    def test_no_hint_without_reason(self):
        self.assertEqual(self.hints("grep foo"), "")
        self.assertEqual(self.hints("cat gibtsnicht_und_nichts_aehnliches"), "")


if __name__ == "__main__":
    unittest.main()
