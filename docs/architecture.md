# Architecture

## Cross-platform approach

Keep business rules and persistence platform-neutral. Use PySide6 for the desktop shell and Qt worker threads for work that must not block the UI. Use `platformdirs` for configuration, data, and log paths. A `FileWatcher` interface isolates event monitoring; `watchdog` provides a portable implementation, while periodic scans and startup reconciliation recover missed events.

## Components

- `core`: domain objects, taxonomy policy, classification orchestration, safe organization, and recovery.
- `platforms`: OS paths, watcher integration, startup integration, and packaging hooks.
- `ui`: first-run setup, dashboard, settings, review, history, and logs.
- SQLite repository: migrations and tables for files, approved categories, tags, corrections, review queue, operation journal, and audit history.
- Ollama client: loopback-only requests, bounded timeouts, response validation, batch model reuse, and setup diagnostics.

## Classification policy

Deterministic rules handle clear file types. Bounded document extraction supplies text to Ollama for semantic cases. The model can select only approved category and subcategory pairs. Proposed categories and tags remain pending until a person approves them. Uncertain or unsupported files go to review.

## Safe organization workflow

1. Confirm that the file is regular and stable across a settling interval.
2. Record source identity and classification in SQLite.
3. Journal the intended destination before filesystem changes.
4. Create a unique destination without overwriting an existing path.
5. Copy, flush, and verify the destination against the source.
6. Remove the source only after verification; mark the operation complete.
7. Reconcile pending operations at startup and route ambiguous cases to review.

Never delete a file as an organization action. Do not follow symlinks or process paths outside selected roots. Dry-run is the initial default.

## Packaging and releases

Build and validate each target on native CI runners. Fedora RPM is the primary Linux package; AppImage is an additional Linux format. Windows uses an installer. macOS uses a signed/notarized app or DMG when signing credentials are available. Installers exclude Ollama model data and explain how to install Ollama and the selected model.
