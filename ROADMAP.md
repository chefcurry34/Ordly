# Roadmap

The goal is a reliable desktop organizer for Linux, Windows, and macOS. Build vertical slices that preserve user trust: observe and preview first, ask for review when uncertain, and enable movement only after recovery behavior is proven.

## 0. Stabilize the foundation — next

- Resolve the documented database and metadata issues in `PROJECT_STATUS.md`.
- Add transactional SQLite migrations and tests for schema upgrades.
- Strengthen taxonomy validation and define first-run approval of the starter taxonomy.
- Add repository APIs for file classification states, pending review, tag suggestions/approval, and consistent category/subcategory assignment.
- Adopt an explicit status-transition model for discovered, classified, review, moving, organized, and error states.
- Decide whether the distribution/package name should align with Ordly and fix the MIT metadata mismatch.

**Exit condition:** database rules are validated and tested; categories and tags cannot become active from model output alone.

## 1. Safe local discovery and preview

- Add a settings model for source Downloads folder, destination root, model choice, confidence threshold, and dry-run behavior.
- Use `platformdirs` for per-user config/data/state/log paths.
- Implement explicit file scanning without moving files.
- Filter hidden/transient files; detect incomplete downloads with repeated metadata checks and content identity checks.
- Classify only deterministic types at first (for example common images, media, installers, archives, scripts, CAD, and 3D-printing formats).
- Add a simple reviewable preview showing source, proposed approved destination, reason, and uncertainty.

**Exit condition:** a user can select folders, scan sample files, and see safe previews; no file is moved.

## 2. Desktop review workflow

- Build the PySide6 shell and first-run setup.
- Show scan/monitor status, selected folders, review queue, approved taxonomy, category suggestions, history, and useful errors.
- Add explicit approve/reject/rename controls for category and tag suggestions.
- Allow the user to correct a file classification and save the correction for matching content.
- Use Qt worker threads/signals so scans and local inference do not freeze the UI.
- Make controls and status understandable to non-technical users; design around organizer tasks rather than a generic dashboard template.

**Exit condition:** users can configure and review classification results entirely through the GUI, still without automatic file movement.

## 3. Local semantic classification

- Implement bounded and safe text extraction for TXT/MD/CSV, PDF, DOCX, and XLSX; add other formats incrementally.
- Keep archive inspection bounded, reject path traversal/symlinks where relevant, and never execute archive contents.
- Add a loopback-only Ollama client with finite timeouts, bounded request/response size, retry policy for transient failures, and clear missing-runtime/model guidance.
- Validate structured model output against approved categories, confidence limits, and schema; treat filenames and extracted content as untrusted prompt data.
- Use `qwen3:1.7b` by default, optionally `qwen3:4b`. Load only when needed, reuse through a batch, and use an approximately five-minute idle keep-alive.
- Send low-confidence, unsupported, or invalid outputs to review. Store proposed taxonomy/tag changes as pending suggestions only.

**Exit condition:** offline local classification works with bounded inputs and clear review behavior; verify no app request sends file contents outside loopback.

## 4. Safe organization and recovery

- Implement an operation journal and collision-safe destination reservation.
- Verify source identity before/after classification and during transfer.
- Copy to a new exclusive target, flush it, verify size/hash, then remove source only after verification; never overwrite or delete as an independent action.
- On interruption, inspect source and destination and surface recovery choices. Never silently retry an ambiguous move.
- Keep dry-run as the default. Add an explicit opt-in for automatic organization only after recovery and safety tests pass.
- Add fault-injection tests for collisions, changing files, permission errors, crashes at each move stage, and duplicate files.

**Exit condition:** recovery is deterministic after interruption, and automated tests show no silent overwrite or source loss.

## 5. Background monitoring and startup

- Add `watchdog` event monitoring behind a small platform interface.
- Watcher callbacks only enqueue file paths; workers perform stability checks and processing.
- Add a periodic/resume scan to cover missed events and reconcile operations on startup.
- Add opt-in launch-at-login/startup per OS, with user-visible pause/resume and clear monitoring status.

**Exit condition:** event watching is lightweight, restart-safe, and validated on all supported operating systems.

## 6. Packaging and release

- Establish CI for lint, unit/integration tests, and native build jobs.
- Fedora first: build an RPM and test install/uninstall and desktop integration; then AppImage.
- Add Windows installer and macOS app/DMG through native runners; handle signing/notarization when credentials are available.
- Keep app and model installs separate. Provide Ollama/model setup steps without claiming Ollama exists already.
- Create GitHub Releases with artifacts, checksums, upgrade/rollback guidance, privacy documentation, and clear supported-platform matrix.

**Exit condition:** a non-programmer can download, install, configure, and remove the app using platform-specific instructions; each released artifact is built and tested on its target platform.

## Working order for the next session

1. Read `AGENTS.md` and `PROJECT_STATUS.md`.
2. Fix migration and taxonomy invariants in the SQLite layer; add tests for the known edge cases.
3. Add an application settings model and platformdirs paths.
4. Implement a scan-only preview path before any Ollama integration or movement code.
5. Keep the app in dry-run mode until the safe move journal and recovery checks exist.
