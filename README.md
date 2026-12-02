# shell-tips – kleine Hinweise für die bash

Ein Helfer für Linux-Einsteiger, der sich ins normale Ubuntu-Terminal einfügt.
Läuft komplett offline, ohne KI und ohne Zusatzpakete (nur Python 3, das Ubuntu mitbringt;
für deutsche Befehlserklärungen empfohlen: `manpages-de`).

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

**Befehle erklären**, mit allen Schaltern, auf Deutsch:

```
$ ? tar -xzf datei.tar.gz
▸ tar – ein Archivierungswerkzeug
    -x   auch: --extract, --get
        entpackt Dateien aus einem Archiv. …
    -z   auch: --gzip, --gunzip, --ungzip
        filtert das Archiv mit gzip(1).
    -f datei.tar.gz   auch: --file
        verwendet Archivdatei oder Geräte-ARCHIV. …
```

`? tar` allein listet alle Schalter, nach Gruppen sortiert (lange Listen öffnen sich in `less`).
Unterbefehle gehen auch: `? git commit -am text`. `?` erkennt das selbst: Ist das erste Wort ein
installierter Befehl und folgen Schalter (oder nichts), wird erklärt, sonst nach einer Anleitung gesucht.

Die Erklärungen stammen aus den Handbuchseiten. Für deutsche Texte einmal installieren:

```bash
sudo apt install manpages-de
```

Fehlt eine deutsche Seite, nimmt shell-tips die englische und sagt das dazu. Findet `?` keine
passende Anleitung, schlägt es Befehle aus den deutschen Kurzbeschreibungen der Handbuchseiten vor
(wie `apropos`, aber auf Deutsch).

**Befehle und Schalter wählen mit Strg+Leertaste**, direkt beim Tippen:

```
 tar – ein Archivierungswerkzeug
 Suchen: kompr█                                              13 Treffer
 ──────────────────────────────────────────────────────────────────────
   -j, --bzip2                     filtert das Archiv mit bzip2(1).
   -J, --xz                        filtert das Archiv mit xz(1).
 ✓ -z, --gzip, --gunzip, --ungzip  filtert das Archiv mit gzip(1).
 ──────────────────────────────────────────────────────────────────────
  filtert das Archiv mit gzip(1).
 ──────────────────────────────────────────────────────────────────────
 Zeile: tar -x -z
 ↑↓ wählen · Enter übernehmen · Tab ganze Erklärung · Esc fertig · Strg+C abbrechen
```

Was die Liste zeigt, hängt davon ab, was schon in der Zeile steht:

- **leere Zeile oder halbes erstes Wort:** passende Befehle und fertige Beispiele aus der
  Wissensbasis. Tipp „entpacken“, und `unzip datei.zip` oder `tar -xf archiv.tar.gz` stehen oben.
  Ein Beispiel übernimmt die ganze Zeile. Ein Befehl kommt in die Zeile, danach geht es mit
  seinen Schaltern weiter.
- **ein Befehl steht schon da:** seine Schalter aus der Handbuchseite. Schon getippte sind mit ✓
  markiert. Braucht ein Schalter einen Wert (`-f ARCHIV`), wird danach gefragt.

Mit Esc landet die Zeile wieder in der Eingabe, **ausgeführt wird nichts**. Du ergänzt, was
fehlt, und drückst selbst Enter. Strg+C bricht ab und lässt die Zeile, wie sie war.

Sollte das Terminal danach doch einmal nichts mehr anzeigen (etwa weil die Auswahl hart
beendet wurde): blind `reset` tippen und Enter drücken. shell-tips stellt den Zustand des
Terminals nach der Auswahl aber selbst wieder her.

Vorschläge, die schon *während* des Tippens unter der Zeile erscheinen (wie in der fish-Shell),
kann bash von sich aus nicht. Deshalb gibt es sie auf Abruf mit Strg+Leertaste.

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
Es führt nie selbst etwas aus (zum Erklären liest es nur die Handbuchseite, es ruft nicht `befehl --help` auf).

## Installieren

Aus der Release-ZIP (empfohlen):

```bash
unzip releases/shell-tips-v1.3.2.zip -d /tmp
bash /tmp/shell-tips/install.sh
```

`install.sh` kopiert das Programm nach `~/.local/share/shell-tips/` und trägt eine Zeile in
`~/.bashrc` ein, die auf diese Kopie zeigt. Das Repo selbst wird danach nicht mehr gebraucht.
Danach ein neues Terminal-Fenster öffnen.

Direkt aus dem Repo (testet, packt und installiert die ZIP): `tools/build.sh install`

Wieder entfernen: `~/.local/share/shell-tips/install.sh --uninstall`
(nimmt die Zeile aus `~/.bashrc` und löscht `~/.local/share/shell-tips/`).

Ein Update ist dasselbe wie die Installation: neue ZIP entpacken, `install.sh` ausführen.

## Bedienung

| Befehl                 | Was passiert                                         |
|------------------------|------------------------------------------------------|
| `? stichworte`         | nachschlagen                                         |
| `? befehl`, `? befehl -x …` | Befehl bzw. benutzte Schalter erklären          |
| Strg+Leertaste         | passende Befehle bzw. Schalter suchen und in die Zeile übernehmen |
| `shell-tips stichworte` | dasselbe                                             |
| `shell-tips off` / `on` | Hinweise nach Fehlern für dieses Fenster ab/an       |
| `shell-tips help`  | Hilfe und wo eigene Einträge hingehören              |
| `shell-tips greeting off` / `on` | Hinweis beim Öffnen eines Terminals dauerhaft ab/an |

Beim Öffnen eines neuen Terminals erinnert eine Zeile daran, dass shell-tips läuft:

```
💡 shell-tips läuft – nachschlagen: ? zip entpacken · Hilfe: shell-tips help
```

Sie erscheint einmal pro Fenster (nicht noch mal in einer `bash` darin).
`shell-tips greeting off` legt dafür die Datei `~/.config/shell-tips/no-greeting` an.
Wer nicht mehr weiter weiß: `?` allein oder `? shell-tips` zeigen, wo die Hilfe ist.
`shell-tips help` listet alle Befehle und Schalter auf.

## Selbst erweitern

Das ganze Wissen steht in zwei Textdateien, die man gut lesen kann:

- [data/tasks.txt](data/tasks.txt) – für `?`
- [data/errors.txt](data/errors.txt) – einfache Regeln für Fehler-Hinweise

Eigene Einträge im selben Format kommen nach `~/.config/shell-tips/tasks.txt` bzw.
`~/.config/shell-tips/errors.txt`. Sie werden zusätzlich geladen.

Die klügeren Prüfungen, die im Dateisystem nachsehen, sind Python-Funktionen in
[shell_tips/core.py](shell_tips/core.py) (`check_…`). Eine neue Prüfung ist eine Funktion, die einen
Hinweis-Text oder `None` zurückgibt. Danach kommt sie in die Liste `SMART_CHECKS`.
Aufs System schaut sie nur über das übergebene `system`-Objekt (siehe unten).

## Wie es funktioniert

- `shell-tips.bash` hängt sich in `PROMPT_COMMAND` ein. Das läuft vor jedem neuen Prompt.
  War der letzte Befehl erfolgreich, passiert nichts. Ist er fehlgeschlagen, fragt
  es `shell-tips.py` nach einem Hinweis (dauert ca. 50 ms).
- `?` ist ein Alias, der kurz die Dateinamen-Erweiterung abschaltet. So geht auch
  `? wie geht das?` mit Fragezeichen.
- shell-tips sieht nur den Befehl und seinen Exit-Code, nicht die Fehlermeldung.
  Deshalb prüft es lieber im Dateisystem nach, als zu raten.

## Aufbau

| Datei | Aufgabe |
|---|---|
| [shell-tips.bash](shell-tips.bash) | Anbindung an die bash: Hook, `?`-Alias, `shell-tips`-Funktion |
| [shell-tips.py](shell-tips.py) | Startpunkt, den die bash aufruft |
| [shell_tips/cli.py](shell_tips/cli.py) | Kommandozeile: liest Argumente, verbindet Adapter und Kern, gibt aus |
| [shell_tips/picker.py](shell_tips/picker.py) | Auswahl-Oberfläche für Strg+Leertaste (curses): nur Zeichnen und Tasten, die Entscheidungen trifft der Kern |
| [shell_tips/core.py](shell_tips/core.py) | die eigentliche Logik: Suche, Zerlegen der Befehlszeile, Prüfungen, Textausgabe. Rein, ohne Zugriff aufs System |
| [shell_tips/system.py](shell_tips/system.py) | dünner Adapter fürs System: Dateisystem, `apt-cache`, `man`, `apropos`, `less`, Umgebung, Datendateien |

Der Kern bekommt alles, was er übers System wissen muss, über ein `System`-Objekt.
Dadurch lassen sich die Prüfungen mit einem Fake-System testen, und Debian/Ubuntu-Spezifisches
(apt) steckt nur im Adapter.

## Entwickeln, Tests, Releases

```bash
tools/build.sh                       # Tests (wie tools/build.sh test)
tools/build.sh pack                  # Tests + dist/shell-tips-v<version>.zip
tools/build.sh install               # dazu installieren
tools/build.sh release               # dazu nach releases/ kopieren (zum Committen)
```

Für ein neues Release zuerst die Nummer in [VERSION](VERSION) hochzählen und in
[CHANGELOG.md](CHANGELOG.md) einen Abschnitt dafür anlegen, dann `tools/build.sh release`,
als `Release <version>` committen und `v<version>` taggen. Bestehende Release-ZIPs werden
nicht überschrieben.

## Ideen für später

- **Gewohnheiten:** dezente Hinweise wie „`cat x | grep y` geht kürzer: `grep y x`“

## Lizenz

GPL-2.0-or-later, siehe [LICENSE](LICENSE).
