# Ordly — Local AI Downloads Organizer

Ordly is an early-stage desktop application project for organizing Downloads locally with optional local AI classification through Ollama. The long-term target is Linux, Windows, and macOS. File contents must stay on the user's computer; the application must not use cloud inference APIs.

> **Status** Ordly has an early PySide6 scan preview. The core tests pass, and native desktop verification is pending. The preview reads local files and proposes destinations without creating folders or moving files.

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

The tests cover schema upgrades and rollback, taxonomy and tag approval, corrections, file review states, folder settings, and scan-only behavior. An offscreen desktop test runs when PySide6 and platformdirs are installed.

## Scan preview for development

`download_organizer.core.preview.scan_preview` takes a `Settings` instance and an open
`Repository`. Select two existing folders and seed the repository using the trusted defaults
in `config/taxonomy.json`. Run the preview from a worker when integrating it into a UI.

Each result includes the source path, a reason, a status, and a proposed destination when
available. The scan is limited to immediate children of the source folder. It recognizes
common media, installers, archives, scripts, CAD, and 3D printing formats by extension.
A saved content-hash correction takes precedence over extension rules.

## Open the desktop preview

After installing the dependencies, run either command from a graphical desktop session.

```sh
python -m download_organizer
download-organizer
```

On first launch, review and confirm the starter categories. Choose an existing source
folder and an existing destination folder, then select **Scan files**. The results show
proposed paths, files that need review, and files that were changing during the scan.
The window remembers your selections, and scans can be canceled.

Select a result and choose **Change category** to save a correction. Pick an approved category and an optional subcategory. Ordly verifies that the file still matches the preview, then refreshes the results. The choice applies to files with identical contents, even if their names differ. Previewing and correcting categories leave files in place.

Choose **Review category and tag suggestions** to approve, reject, or rename pending suggestions. Suggestions stay inactive until you make a choice.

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
