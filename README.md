# Ordly — Local AI Downloads Organizer

Ordly is an early-stage desktop application project for organizing Downloads locally with optional local AI classification through Ollama. The long-term target is Linux, Windows, and macOS. File contents must stay on the user's computer; the application must not use cloud inference APIs.

> **Status:** The project currently contains its Python package scaffold and SQLite foundation. It does not yet provide a working desktop UI, file scanning, AI classification, or file movement. The launch command is a placeholder and exits with a “not implemented yet” message.

## Requirements

- Python 3.11 or newer
- pip and venv
- A working Qt runtime is installed with the PySide6 project dependency

Ollama is not needed yet. When local AI support is implemented, Ollama and its selected model will remain separate installs; model files will not be bundled with Ordly.

## Set up a development environment

From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

On Windows PowerShell, activate the environment with:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## Run the current checks

After installing the editable package:

```sh
python -m unittest discover -s tests -v
```

The current tests cover SQLite initialization, category suggestion approval and rejection, correction lookup, and file registration without moving it.

## Launch status

The package entry points are reserved, but the GUI is not implemented yet. Running either command currently exits with a placeholder message:

```sh
python -m download_organizer
download-organizer
```

## Design direction

- PySide6 for one desktop UI codebase across Linux, Windows, and macOS.
- Platform-neutral Python core; isolate OS paths, startup integration, and file watching behind adapters.
- `platformdirs` for per-user configuration, data, and log locations.
- SQLite for file metadata, approved taxonomy, tags, corrections, review, and operation history.
- `watchdog` for portable filesystem events, with rescans to recover missed events.
- Ollama through its loopback API only; default model `qwen3:1.7b`, optional `qwen3:4b`; load on demand, reuse during a batch, unload after roughly five idle minutes.
- Fedora RPM and Linux AppImage first, then Windows and macOS packages built on native CI runners. Keep model downloads outside all installers.

See [AGENTS.md](AGENTS.md) for contributor rules, [PROJECT_STATUS.md](PROJECT_STATUS.md) for implemented behavior and limitations, [ROADMAP.md](ROADMAP.md) for development order, and [docs/architecture.md](docs/architecture.md) for the planned component boundaries.

The repository currently includes an MIT `LICENSE` file.
