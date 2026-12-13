<img src="docs/logo.svg" alt="" width="96" align="right">

# shell-tips – small hints for bash

A helper for Linux beginners that fits into the normal Ubuntu terminal.
It runs completely offline, without AI and without extra packages (only the Python 3 that
Ubuntu ships). It speaks English and German.

## Features

**Look up how to do something:**

```
$ ? extract zip
▸ Extract a ZIP file
    unzip file.zip              into the current folder
    unzip file.zip -d folder/   into a specific folder
```

Works with plain sentences („? how do i extract a tar.gz file“), with typos
(„? instal program“) and with keywords in either language: `? zip entpacken` finds the same entry.

**Explain commands**, with all their switches:

```
$ ? tar -xzf file.tar.gz
▸ tar – an archiving utility
    -x   also: --extract, --get
        Extract files from an archive. …
    -z   also: --gzip, --gunzip, --ungzip
        Filter the archive through gzip(1).
    -f file.tar.gz   also: --file
        Use archive file or device ARCHIVE. …
```

`? tar` alone lists every switch, sorted by groups (long lists open in `less`).
Subcommands work too: `? git commit -am text`. `?` tells the cases apart by itself: if the first
word is an installed command followed by switches (or nothing), it explains; otherwise it looks
for an answer.

The explanations come from the man pages, in the chosen language if they are installed
(German: `sudo apt install manpages-de`). If there is no page in that language, shell-tips takes
the other one and says so. If `?` has no ready-made answer, it suggests commands from the short
descriptions of the man pages (like `apropos`).

**Choose commands and switches with Ctrl+Space**, right while typing:

```
 tar – an archiving utility
 Search: compr█                                              13 matches
 ──────────────────────────────────────────────────────────────────────
   -j, --bzip2                     Filter the archive through bzip2(1).
   -J, --xz                        Filter the archive through xz(1).
 ✓ -z, --gzip, --gunzip, --ungzip  Filter the archive through gzip(1).
 ──────────────────────────────────────────────────────────────────────
  Filter the archive through gzip(1).
 ──────────────────────────────────────────────────────────────────────
 Line: tar -x -z
 ↑↓ choose · Enter take over · Tab whole explanation · Esc done · Ctrl+C cancel
```

What the list shows depends on what is already on the line:

- **an empty line or half a first word:** matching commands and complete examples from the
  knowledge base. Type „extract“, and `unzip file.zip` or `tar -xf archive.tar.gz` come first.
  An example takes over the whole line. A command goes onto the line, then the picker
  continues with its switches.
- **a command is already there:** its switches from the man page. Switches already typed are
  marked with ✓. If a switch needs a value (`-f ARCHIVE`), the picker asks for it.

Esc puts the line back into the prompt; **nothing is run**. You add what is missing and press
Enter yourself. Ctrl+C cancels and leaves the line as it was.

**Hints after errors**, all by itself:

```
$ cd documents
bash: cd: documents: No such file or directory
💡 Tip: There is no folder “documents”. Did you mean cd Documents?

$ sudo echo hello > /etc/test.conf
💡 Tip: sudo does not apply to > – your shell writes the file, without admin rights.
        This works: echo hello | sudo tee /etc/test.conf
```

shell-tips only speaks up when it is sure. To be sure, it looks at what is really on the disk
(does the file exist, is it a folder, may I write there, …).

## Installation

### From a release ZIP

Download `shell-tips-v<version>.zip` from [releases/](releases/) (or from
https://github.com/AlexSchmitz222/shell-tips), then:

```bash
dir=$(mktemp -d)
unzip shell-tips-v1.4.1.zip -d "$dir"
bash "$dir/shell-tips/install.sh"
```

`install.sh` copies the program to `~/.local/share/shell-tips/` and adds one line to
`~/.bashrc` that points to this copy. The ZIP is not needed afterwards.
Then open a new terminal window.

An update is the same as the installation: unpack the new ZIP, run `install.sh`.

Remove it again: `~/.local/share/shell-tips/install.sh --uninstall`
(takes the line out of `~/.bashrc` and deletes `~/.local/share/shell-tips/`).

### From source

```bash
git clone https://github.com/AlexSchmitz222/shell-tips
cd shell-tips
tools/build.sh install     # tests, packs the ZIP and installs from it
```

## Usage

| Command                          | What happens                                              |
|----------------------------------|-----------------------------------------------------------|
| `? keywords`                     | look up how to do something                               |
| `? command`, `? command -x …`    | explain a command, or only the switches used              |
| Ctrl+Space                       | search matching commands or switches and put them on the line |
| `shell-tips keywords`            | the same as `?`                                           |
| `shell-tips off` / `on`          | hints after errors off/on for this window                 |
| `shell-tips language de\|en\|system` | the language of all texts                             |
| `shell-tips greeting off` / `on` | the note when a terminal opens, off/on for good           |
| `shell-tips help`                | help, and where own entries go                            |

**Language:** `system` (the default) follows the language of the desktop (`LANGUAGE`, `LC_ALL`,
`LC_MESSAGES`, `LANG`), with English as the fallback. `shell-tips language de` switches to German
regardless of the system. The choice is stored in `~/.config/shell-tips/language`.

When a new terminal opens, one line reminds you that shell-tips is running:

```
💡 shell-tips is running – ? extract zip · Ctrl+Space: choose commands & switches · shell-tips help
```

It appears once per window (not again in a `bash` inside it).
`shell-tips greeting off` creates the file `~/.config/shell-tips/no-greeting` for this.
If you are stuck: `?` alone or `? shell-tips` show where the help is.

**Own entries:** the whole knowledge lives in readable text files,
[data/en/tasks.txt](data/en/tasks.txt) (for `?`) and [data/en/errors.txt](data/en/errors.txt)
(simple rules for hints after errors), with the German versions in [data/de/](data/de/).
Own entries in the same format go to `~/.config/shell-tips/tasks.txt` and
`~/.config/shell-tips/errors.txt`; they are loaded in addition.

## Data and privacy

shell-tips never sends anything anywhere and needs no network. It never runs the commands it
explains (it reads their man pages, it does not call `command --help`). After a failed command
it sees only the command line and its exit code, not the error message, and it keeps no history.
The only files it writes are `~/.config/shell-tips/language` and `~/.config/shell-tips/no-greeting`,
and only when you ask for it.

## Known limitations

- bash cannot show suggestions *while* you type (like the fish shell does). That is why they
  come on request with Ctrl+Space.
- Package hints use `apt`, so they fit Debian and Ubuntu.
- The explanations are only as good as the man pages. Some pages describe their switches in
  running text; shell-tips then finds fewer of them.
- Should the terminal ever stop showing what you type (for example because the picker was killed
  hard): type `reset` blindly and press Enter. shell-tips restores the terminal itself after
  the picker, though.

## Translating

All texts of the program are English source texts in `_("…")` (Python) or `say "…"` (bash).
Translations live in `po/<language>.po`; `tools/i18n.py` handles them without any extra package:

```bash
tools/i18n.py extract   # collect the texts into po/shell-tips.pot
tools/i18n.py update    # merge new texts into po/*.po
tools/i18n.py check     # fail if a translation is missing (part of the tests)
tools/i18n.py compile   # po/*.po → shell_tips/locale/ (done by tools/build.sh)
```

The knowledge base is translated as a whole: `data/<language>/tasks.txt` and `errors.txt`,
with the same `id` for the same entry in every language. That is how the keywords of all
languages stay searchable.

## Development

```bash
tools/build.sh             # translations + tests (same as tools/build.sh test)
tools/build.sh pack        # and dist/shell-tips-v<version>.zip
tools/build.sh install     # and install from that ZIP
tools/build.sh release     # and copy it to releases/ (to be committed)
```

For a release: raise [VERSION](VERSION), add a section to [CHANGELOG.md](CHANGELOG.md),
run `tools/build.sh release`, commit as `Release <version>` and tag `v<version>`.
Existing release ZIPs are never overwritten.

| File | Job |
|---|---|
| [shell-tips.bash](shell-tips.bash) | bash integration: `PROMPT_COMMAND` hook, `?` alias, `shell-tips` function, Ctrl+Space |
| [shell-tips.py](shell-tips.py) | entry point that bash calls |
| [shell_tips/cli.py](shell_tips/cli.py) | command line: reads arguments, wires adapter and core, prints |
| [shell_tips/picker.py](shell_tips/picker.py) | curses frontend for Ctrl+Space: only drawing and keys, the core decides |
| [shell_tips/core.py](shell_tips/core.py) | the logic: search, splitting command lines, checks, texts, language choice. Pure, no access to the system |
| [shell_tips/system.py](shell_tips/system.py) | thin adapter: filesystem, `apt-cache`, `man`, `apropos`, `less`, environment, settings, translations |

The core gets everything it needs to know about the system through a `System` object, so the
checks are tested with a fake system, and Debian/Ubuntu specifics (apt) live only in the adapter.
A new check is a function `check_…` in `core.py` that returns a hint or `None`, listed in `SMART_CHECKS`.

How it works: `shell-tips.bash` hooks into `PROMPT_COMMAND`, which runs before every prompt.
If the last command failed, it asks `shell-tips.py` for a hint (about 50 ms). `?` is an alias
that switches off filename expansion for a moment, so `? how does this work?` works with a
question mark.

## License

Copyright (c) 2026 Alex Schmitz.

- Code: [PolyForm Noncommercial 1.0.0](LICENSE). Free for any non-commercial use, credit is required.
- Tips and other content (`data/`, docs, images): [CC BY-NC 4.0](LICENSE-DATA).

Both are non-commercial and not OSI open-source licences. Releases up to 1.4.1 were published
under GPL-2.0-or-later and stay available under it.

The logo (`docs/logo.svg`) uses the icon "console-line" from [Material Design Icons](https://pictogrammers.com/library/mdi/) by Pictogrammers, Apache-2.0.
