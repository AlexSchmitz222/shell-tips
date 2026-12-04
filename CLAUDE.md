# shell-tips – Hinweise für Claude

## Sprachen (seit 1.4.0)

shell-tips ist zweisprachig (Englisch + Deutsch), wie es die globalen Regeln (`~/.claude/CLAUDE.md`) verlangen. Die frühere Ausnahme „nur Deutsch“ ist damit erledigt (umgesetzt am 2026-12-03).

- **Meldungen:** Alle Texte sind englische Quelltexte. In Python stehen sie in `_("…")` (aus `core.py`). In `shell-tips.bash` und `install.sh` laufen sie über `__shell_tips_say "…"` bzw. `say "…"`, das `shell-tips.py say` aufruft. Platzhalter: in Python benannt (`{name}` + `.format`), in Bash positionell (`{}`).
- **Übersetzungen:** `po/de.po`, gepflegt mit `tools/i18n.py extract|update|check|compile`. Die `.mo` landet in `shell_tips/locale/` (ignoriert, von `tools/build.sh` kompiliert und mitgepackt). Ein neuer Text braucht immer auch die deutsche Übersetzung, sonst schlägt `i18n.py check` fehl.
- **Sprachwahl:** `shell-tips language de|en|system`, gespeichert in `~/.config/shell-tips/language`. Entschieden wird in `core.choose_language`.
- **Wissensbasis:** `data/<sprache>/tasks.txt` und `errors.txt`. Einträge sind über `id = …` verknüpft und stehen in beiden Sprachen in derselben Reihenfolge mit denselben Befehlen (ein Test prüft das). Wer einen Eintrag ändert oder hinzufügt, macht das in beiden Sprachen.
- **Handbuchseiten/apropos:** zuerst in der gewählten Sprache, sonst in der anderen (`man -L`, `apropos -L`).
- **Tests:** decken beide Sprachen ab. Deutsche Texte werden über `po/de.po` geprüft (`use_language("de")` in den Tests).
- **Logo:** `docs/logo.svg` (Material Design Icons „console-line“, Apache-2.0), Regeln in der globalen CLAUDE.md.
