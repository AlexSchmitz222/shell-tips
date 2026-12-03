# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
