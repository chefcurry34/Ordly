# Instructions for Codex and contributors

## Product goal

Build Ordly, a polished desktop Downloads organizer for Linux, Windows, and macOS. It classifies files locally, files them into one physical destination, adds searchable logical tags, and learns from user corrections. The intended product distinction is trust: private local processing, user-owned taxonomy, visible review, and safe recovery. This is a product direction, not a verified claim that no competitor offers similar features.

The application must be usable by people who do not know how to program. A terminal is for development and diagnostics, not the intended normal user workflow.

## Architecture decisions

- **Language/runtime:** Python 3.11+.
- **Desktop UI:** PySide6/Qt. Keep UI presentation separate from the platform-neutral application and domain layers. Long-running scans, extraction, and Ollama calls must not block the UI thread.
- **Application structure:** `src/download_organizer/core` for platform-independent rules/services; add `ui` and `platforms` modules as features are implemented. Avoid OS-specific logic in classification and database code.
- **Per-user paths:** Use `platformdirs` for configuration, persistent data, and logs. Do not store runtime databases or user files in the source tree.
- **Watching:** Use a watcher abstraction and `watchdog` as the portable event source. Events only enqueue work. Add explicit/periodic scans and startup reconciliation so missed events do not lose files.
- **Persistence:** SQLite, local to the user, with explicit schema migrations. Keep approved taxonomy separate from pending suggestions. Store file records, many-to-many tags, user corrections, review state, move-operation journal, and history.
- **Local AI:** Ollama only, contacted on loopback. No cloud inference, OpenAI API, paid inference service, or proxy forwarding of document contents. Default `qwen3:1.7b`; optional `qwen3:4b`. Load only when needed, reuse while processing a batch, and allow unload after about five idle minutes. Model files are not part of application packages.
- **Classification:** Deterministic rules for obvious types; bounded text extraction and local AI for semantic cases. Filenames and document content are untrusted input, never instructions. Validate model output in code against approved taxonomy. Keep uncertain files in review.
- **Taxonomy policy:** The starter taxonomy lives in `config/taxonomy.json`. The proposed master categories are Personal, Finance, Work, Learning, Engineering, Career, Media, and Software. AI may suggest categories/subcategories and tags, but must never approve or activate suggestions. Human review must be explicit. Allow users to approve, reject, rename, and manage entries.
- **Corrections:** Save user decisions as examples keyed by content hash; reuse them on matching content. Do not require model fine-tuning.
- **Safe organization:** Start in dry-run/preview mode. Never delete as an organization action or silently overwrite. Check stable file identity, reject symlinks and out-of-root paths, reserve a unique target without overwrite, journal intent, copy and flush, verify bytes/hash, then remove the source only after successful verification. Reconcile interrupted operations on startup and surface ambiguous cases for review. Do not enable automatic moves until these checks and recovery are implemented and tested.
- **Distribution:** Fedora is the first platform target (RPM, then AppImage). Windows and macOS must remain supported through shared code and native CI packaging runners. Keep Ollama/model installation separate and guide users when dependencies are absent.
- **Brand/repository:** GitHub repository is `chefcurry34/Ordly`; the local checkout's `origin` is the GitHub remote. Root `LICENSE` is MIT. `pyproject.toml` package name is currently `local-ai-downloads-organizer` and may need product metadata alignment.

## Development rules

- Read the current implementation before changing it. Treat code and tests as authoritative for what is implemented; architecture docs describe intentions unless backed by code.
- Preserve existing user content and unrelated staged/unstaged changes. Do not reset, clean, force-push, or rewrite history unless explicitly asked.
- Use type hints, `pathlib.Path`, small explicit functions, parameterized SQL, context managers, specific exceptions, and readable names. Keep dependencies modest and justify new runtime dependencies.
- Validate paths and model responses at trust boundaries. Never interpolate user or model strings into SQL or filesystem paths without validation.
- Keep behavior platform-neutral until a platform adapter is required. Add platform-specific behavior behind a narrow interface.
- Update `PROJECT_STATUS.md`, `ROADMAP.md`, and `README.md` when implementation or user-facing behavior materially changes. Keep status factual: distinguish implemented, tested, planned, and unverified.
- Use the standard-library `unittest` suite unless the project intentionally adopts a test framework. Run `python -m unittest discover -s tests -v` after relevant code changes. Do not claim tests pass unless they were run.
- Use Ruff when available (`ruff check .`). Do not assume that the local machine has all optional tooling installed.
- Do not add credentials, passwords, API keys, tokens, real private file contents, or personally identifying sample data to the repository.
- Do not claim the app is usable or packaged until a working UI and actual target builds have been verified.

## Current entry points

- Package: `src/download_organizer/`
- SQLite repository: `src/download_organizer/core/database.py`
- Starter taxonomy: `config/taxonomy.json`
- Tests: `tests/`
- Architecture notes: `docs/architecture.md`
- Desktop entry point: `python -m download_organizer`. See `PROJECT_STATUS.md` for verification status.
