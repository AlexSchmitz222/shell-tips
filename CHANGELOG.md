# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- Licence changed from GPL-2.0-or-later to PolyForm Noncommercial 1.0.0 for the code and
  CC BY-NC 4.0 for the tips and other content (attribution, non-commercial).
  Earlier releases keep the licence they were published under.

## [1.4.1] - 2026-12-05

### Fixed

- `?` no longer leaves filename expansion switched off when it runs in a pipe or in the
  background, and it keeps a `set -f` the user had set on purpose.
- The system language follows gettext: the first non-empty one of `LANGUAGE`, `LC_ALL`,
  `LC_MESSAGES`, `LANG` decides, and `C`/`POSIX` means English.
- The installed `install.sh` and `shell-tips.py` are executable again, so
  `~/.local/share/shell-tips/install.sh --uninstall` works after `tools/build.sh install`.
- The line in `~/.bashrc` is guarded with a file check, so a removed installation does not
  print an error in every new shell. Installing again keeps the first `.bashrc` backup and
  no longer piles up blank lines.
- Ctrl+Space does not hand path-like names (`./run.sh`) to `man`.
- File names with control characters are no longer shown in "did you mean" hints.
- `shell-tips` and `shell-tips greeting` work in shells with `set -u`.
- The README unpacks the release ZIP into a private temporary folder.

## [1.4.0] - 2026-12-03

### Added

- English: shell-tips speaks English and German. `shell-tips language de|en|system` chooses
  the language; `system` (the default) follows the desktop language, with English as fallback.
- The knowledge base exists per language (`data/en/`, `data/de/`), linked by an `id` per entry,
  so `?` finds answers with keywords of either language.
- Man pages and `apropos` prefer the chosen language and fall back to the other one.
- `tools/i18n.py` (extract, update, check, compile) and `po/de.po`; the tests check that
  every text is translated.

### Changed

- All texts are English source texts with gettext; German is a translation. This includes
  the texts of `shell-tips.bash` and `install.sh`.
- The README is in English.

## [1.3.2] - 2026-12-02

### Changed

- The build script moved to `tools/build.sh` and gained a `test` mode (also the default).
  A release needs a section in this changelog.
- SPDX license line in every source file.

## [1.3.1] - 2026-12-01

### Fixed

- The terminal is restored after the Ctrl+Space picker, even if the picker was killed:
  tty settings, cursor and the normal screen come back.

## [1.3.0] - 2026-12-01

### Added

- Ctrl+Space picker: a searchable list for the line being typed – installed commands and
  complete examples on an empty line, the switches of the command from its man page
  otherwise. Enter takes an item over, Esc puts the line back; nothing is executed.

## [1.2.0] - 2026-12-01

### Added

- `? <command>` lists every switch of a command from its man page (German if
  `manpages-de` has it); `? <command line>` explains only the switches used.
- Searches that are not fully covered by the tasks show German `apropos` suggestions.

## [1.1.0] - 2026-12-01

### Added

- A bare `?` points to `shell-tips help`, which lists every command and switch.
- A one-line greeting in new terminals, switched off with `shell-tips greeting off`.

## [1.0.0] - 2026-12-01

### Added

- `?` looks up how to do common tasks (German, typo-tolerant).
- Hints after failed commands, based on checks of the filesystem.
- Installation as a copy in `~/.local/share/shell-tips` with one line in `~/.bashrc`;
  `install.sh --uninstall` removes both.

[1.4.0]: https://github.com/AlexSchmitz222/shell-tips/compare/v1.3.2...v1.4.0
[1.3.2]: https://github.com/AlexSchmitz222/shell-tips/compare/v1.3.1...v1.3.2
[1.3.1]: https://github.com/AlexSchmitz222/shell-tips/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/AlexSchmitz222/shell-tips/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/AlexSchmitz222/shell-tips/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/AlexSchmitz222/shell-tips/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/AlexSchmitz222/shell-tips/releases/tag/v1.0.0
