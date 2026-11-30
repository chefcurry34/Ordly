# Local AI Downloads Organizer

A cross-platform desktop application that organizes files locally with optional local AI classification through Ollama. It targets Linux, Windows, and macOS and does not send files or document contents to cloud inference services.

## Project status

Early development. This repository contains the project foundation and architecture direction; it is not yet a usable application.

## Planned architecture

- **Desktop UI:** PySide6 (Qt), separated from the organizer core.
- **Application core:** Python services for scanning, classification, review, organization, and recovery.
- **Platform adapters:** Portable file watching, startup integration, and OS-specific paths behind interfaces. Use watchdog for event monitoring, plus periodic rescans to recover missed events.
- **Local AI:** Ollama over its loopback HTTP API only. Select a model in settings; load it on demand, reuse it during a batch, and let Ollama unload it after about five idle minutes.
- **Storage:** SQLite for metadata, taxonomy approvals, tags, corrections, review items, operation journal, and history.
- **Safety:** Preview and manual review first. Journal a move, copy to a unique destination, flush and verify it, then remove the source. Review interrupted moves after restart.
- **Packaging:** Build on native CI runners. Target Fedora RPM and Linux AppImage, Windows installer, and macOS app/DMG. Keep Ollama and model installation separate from application packages.

## Development

Requires Python 3.11 or newer. Install in editable mode with development tools:

```sh
python -m venv .venv
. .venv/bin/activate  # Windows: .venv\\Scripts\\activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
```

Run the application after the UI stage is implemented:

```sh
python -m download_organizer
```

## User data and privacy

Configuration, the SQLite database, and logs will use per-user OS data locations. Users choose the Downloads and destination folders. Ollama must be installed separately; model files are not bundled with installers.

## License

License selection is pending before the first public release.
