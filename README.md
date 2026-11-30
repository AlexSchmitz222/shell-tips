# shell-tips – kleine Hinweise für die bash

Ein Helfer für Linux-Einsteiger, der sich ins normale Ubuntu-Terminal einfügt.
Läuft komplett offline, ohne KI und ohne Zusatzpakete (nur Python 3, das Ubuntu mitbringt).

## Was es kann

**Nachschlagen, wie etwas geht:**

```
$ ? zip entpacken
▸ ZIP-Datei entpacken
    unzip datei.zip              ins aktuelle Verzeichnis
    unzip datei.zip -d ordner/   in einen bestimmten Ordner
```

Funktioniert mit normalen deutschen Sätzen („? wie entpacke ich eine tar.gz datei“),
mit Tippfehlern („? instalieren“) und mit englischen Stichworten.

**Hinweise nach Fehlern**, ganz von selbst:

```
$ cd dokumente
bash: cd: dokumente: No such file or directory
💡 Tipp: Den Ordner „dokumente“ gibt es nicht. Meintest du cd Dokumente?

$ sudo echo hallo > /etc/test.conf
💡 Tipp: sudo gilt nicht für > – das Schreiben in die Datei macht deine Shell ohne Admin-Rechte.
         So geht's: echo hallo | sudo tee /etc/test.conf
```

shell-tips meldet sich nur, wenn es sich sicher ist. Es schaut dafür nach, was wirklich auf
der Platte liegt (gibt es die Datei, ist das ein Ordner, darf ich da schreiben, …).
Es führt nie selbst etwas aus.

## Installieren

```bash
./install.sh
```

Das trägt eine Zeile in `~/.bashrc` ein. Danach ein neues Terminal-Fenster öffnen.
Wieder entfernen: `./install.sh --uninstall`

Ordner verschoben? Einfach `./install.sh` im neuen Ordner noch mal ausführen, der alte Eintrag wird dabei ersetzt.

## Bedienung

| Befehl                 | Was passiert                                         |
|------------------------|------------------------------------------------------|
| `? stichworte`         | nachschlagen                                         |
| `shell-tips stichworte` | dasselbe                                             |
| `shell-tips off` / `on` | Hinweise nach Fehlern für dieses Fenster ab/an       |
| `shell-tips help`  | Hilfe und wo eigene Einträge hingehören              |

## Selbst erweitern

Das ganze Wissen steht in zwei Textdateien, die man gut lesen kann:

- [data/tasks.txt](data/tasks.txt) – für `?`
- [data/errors.txt](data/errors.txt) – einfache Regeln für Fehler-Hinweise

Eigene Einträge im selben Format kommen nach `~/.config/shell-tips/tasks.txt` bzw.
`~/.config/shell-tips/errors.txt`. Sie werden zusätzlich geladen.

Die klügeren Prüfungen, die im Dateisystem nachsehen, sind Python-Funktionen in
[shell_tips.py](shell_tips.py) (`check_…`). Eine neue Prüfung ist eine Funktion, die einen
Hinweis-Text oder `None` zurückgibt. Danach kommt sie in die Liste `SMART_CHECKS`.

## Wie es funktioniert

- `shell-tips.bash` hängt sich in `PROMPT_COMMAND` ein. Das läuft vor jedem neuen Prompt.
  War der letzte Befehl erfolgreich, passiert nichts. Ist er fehlgeschlagen, fragt
  es `shell_tips.py` nach einem Hinweis (dauert ca. 50 ms).
- `?` ist ein Alias, der kurz die Dateinamen-Erweiterung abschaltet. So geht auch
  `? wie geht das?` mit Fragezeichen.
- shell-tips sieht nur den Befehl und seinen Exit-Code, nicht die Fehlermeldung.
  Deshalb prüft es lieber im Dateisystem nach, als zu raten.

## Tests

```bash
python3 -m unittest discover tests
```

## Ideen für später

- **Befehl erklären:** halb getippte Zeile + Strg+Leertaste → Erklärung der Optionen
- **Gewohnheiten:** dezente Hinweise wie „`cat x | grep y` geht kürzer: `grep y x`“

## Lizenz

GPL-2.0-or-later, siehe [LICENSE](LICENSE).
