# Project status

**Last reviewed:** 2026-11-30

**Repository:** `chefcurry34/Ordly`

**Baseline commit:** `fc0bb79` (`Merge Ordly starter with organizer foundation`)

**Stage:** Early foundation; not yet a usable desktop application.

## Product direction

Ordly is intended to be a cross-platform, local-first Downloads organizer. Its intended distinction is a safer, user-correctable workflow: local AI, an explicitly managed taxonomy, review when uncertain, and recoverable file operations. This positioning has not been validated against competitors.

Target users should not need a terminal. The UI should make the organizer's status, review decisions, selected folders, and recovery information clear. Do not build a generic dashboard without first grounding it in these user tasks.

## Implemented

- GitHub repository and local checkout are connected at `origin`; `main` was pushed through commit `fc0bb79` and was clean/up to date at the last repository check.
- Python `src/` package scaffold targeting Python 3.11+.
- Dependency declarations for PySide6, platformdirs, watchdog, and httpx.
- Architecture notes describing cross-platform boundaries, local Ollama, SQLite, safe moves, and packaging direction.
- Starter taxonomy file with the proposed Personal, Finance, Work, Learning, Engineering, Career, Media, and Software categories.
- SQLite schema version 1 with tables for categories/subcategories, pending category suggestions, file records, tags and file tags, content-hash corrections, operation journal, and history.
- Repository methods for seeding the starter taxonomy, listing approved taxonomy, queueing category suggestions, approving/rejecting suggestions, registering discovered file metadata, and saving/finding corrections.
- Six standard-library `unittest` cases for taxonomy suggestion approval/rejection, correction lookup/validation, and safe file registration.
- MIT `LICENSE` exists at the repository root.

## Verification recorded

During the previous development turn, the following completed successfully:

```text
PYTHONPATH=src python -m unittest discover -s tests -v
Ran 6 tests ... OK
python -m compileall -q src tests
config/taxonomy.json parsed successfully as JSON
```

These checks verify the current database slice only. They do not demonstrate a working GUI, classifier, file watcher, move service, or installer.

## Not implemented

- Working PySide6 window, first-run setup, dashboard, settings, review UI, history, logs, and category/tag management UI.
- File discovery/scanning, incomplete-download detection, stable-file checks, or background watching.
- Deterministic classifier, document text extraction, OCR, archive inspection, or Ollama client/model selection/setup.
- AI-generated tag suggestions or human tag approval workflows.
- File organization/movement, dry-run preview pipeline, duplicate handling, safe path validation at move time, move recovery, or automatic startup.
- Persistent OS-specific user paths wired through `platformdirs`.
- SQLite migration runner beyond the current initial version marker.
- Platform-specific RPM, AppImage, Windows, or macOS packaging and release CI.
- Confirmed GitHub Actions builds or target-platform testing.

`src/download_organizer/__main__.py` is deliberately a placeholder: launching it raises `SystemExit("The desktop application is not implemented yet.")`. The project is not ready for ordinary users.

## Known limitations and risks to address

These are findings from code review, not all reproduced runtime failures:

1. `Repository.seed_taxonomy()` marks every supplied category and subcategory approved. Only pass the trusted bundled defaults to it; define first-run behavior so user-proposed taxonomy is not implicitly treated as a permanent decision.
2. `Repository.load_taxonomy()` does only basic shape checks. Add strict safe-name, duplicate, size, and relationship validation before taxonomy values can be used in filesystem paths.
3. `files.subcategory_id` references a subcategory independently of `files.category_id`; the schema does not enforce that both belong together. Add a composite relationship or enforce it in repository methods before classification persistence is added.
4. `save_correction()` has a uniqueness constraint containing nullable `subcategory_id`; SQLite treats `NULL` values as distinct, so repeated master-category-only corrections may accumulate. Use a normalized key or partial unique indexes and test this case.
5. `category_suggestions` has no deduplication or strict input validation. Add validation and an explicit duplicate policy before connecting it to model output.
6. Schema version 1 is recorded, but there is no upgrade migration framework. Add ordered, transactional migrations before shipping persisted databases to users.
7. `pyproject.toml` currently says `License pending` while the repository contains an MIT license. Align package metadata with the actual chosen license before publishing packages.
8. Project metadata uses the distribution name `local-ai-downloads-organizer`; decide whether that is intentional or should align with the Ordly product name.

No cloud AI or secrets are configured in the repository. The old standalone `~/.local/bin/download-agent-v2` prototype was inspected as reference but is outside this checkout; it has not been integrated or modified.
