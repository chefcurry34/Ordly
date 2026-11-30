# Roadmap

The goal is a reliable desktop organizer for Linux, Windows, and macOS. Build vertical slices that preserve user trust: observe and preview first, ask for review when uncertain, and enable movement only after recovery behavior is proven.

## 0. Stabilize the foundation

- Implemented transactional SQLite upgrades, taxonomy validation, safe category assignments, pending category and tag approval, and classification/review APIs.
- Aligned license metadata with the repository's MIT license and kept the existing distribution name.
- Added first-run confirmation before importing the starter taxonomy into the user's database.

## 1. Safe local discovery and preview — desktop verification next

- Implemented the dry-run settings model, per-user path adapter, and explicit read-only scan of a selected folder.
- The preview skips hidden and transient files, checks source stability, and proposes destinations using saved content corrections and approved deterministic categories.
- Added desktop folder selection and cancelable background scans. The results table shows each source, status, proposed destination, and reason.
- Added per-user folder preferences and database storage. Verify the desktop workflow with a native Qt runtime on Fedora.

**Exit condition:** a user can select folders, scan sample files, and see a safe preview through the desktop UI.

## 2. Desktop review workflow

- Extend the preview window with a persistent review queue, approved taxonomy, category suggestions, and history.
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

1. Run the offscreen workflow test and verify a native desktop preview on Fedora.
2. Let users correct a preview classification and reuse the decision on matching content.
3. Add category and tag management and surface pending suggestions for review.
4. Keep the workflow in dry-run mode through review and local classification development.
