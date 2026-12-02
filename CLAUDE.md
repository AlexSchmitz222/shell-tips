# shell-tips – Hinweise für Claude

## Offen: voll zweisprachig machen (Englisch + Deutsch)

Nach den globalen Regeln (`~/.claude/CLAUDE.md`) ist die Projektsprache Englisch, Deutsch gibt es nur als Übersetzung. shell-tips ist bisher ein rein deutsches Werkzeug. Das ist eine **bewusst offene Ausnahme**, bis dieser Umbau in diesem Projekt angestoßen wird (Entscheidung vom 2026-12-02). Bis dahin bleiben die Ausgaben des Werkzeugs, die Wissensbasis und die README deutsch. Neue Dateien, Code-Kommentare, CHANGELOG und Commit-Nachrichten sind schon jetzt englisch.

Was der Umbau umfasst:

- **Meldungen:** Alle Texte des Werkzeugs (`shell_tips/*.py`, `shell-tips.bash`, `install.sh`) als englische Quelltexte mit gettext, dazu Deutsch als `po/de.po`.
- **Sprachwahl:** Die Sprache ist wählbar, unabhängig von der des Systems: Systemsprache oder jede mitgelieferte Übersetzung, z. B. `shell-tips language de|en|system`.
- **Wissensbasis je Sprache:** `data/tasks.txt` und `data/errors.txt` gibt es pro Sprache. Die Stichwörter bleiben in beiden Sprachen suchbar.
- **Suche in beiden Sprachen:** Die Sprachlogik in `core.py` (Wortendungen, Füllwörter) muss Englisch und Deutsch können. Bei Man-Pages und `apropos` wird die gewählte Sprache bevorzugt, ersatzweise die andere.
- **Begleitende Texte:** README auf Englisch. Die Tests decken beide Sprachen ab.
- **Version:** Das ist ein neues Feature, also eine neue Minor-Version.
