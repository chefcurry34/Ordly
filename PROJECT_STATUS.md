# Project status

**Last reviewed:** 2026-11-30

**Repository:** `chefcurry34/Ordly`

**Stage:** Early desktop preview implementation. The Qt workflow still needs runtime verification.

## Implemented

- Python 3.11+ package scaffold and a starter taxonomy at `config/taxonomy.json`.
- Transactional schema upgrades through version 2. The upgrade consolidates repeated category-only corrections, sends files with inconsistent category assignments to review, and protects category/subcategory relationships in SQLite.
- Repository APIs for approved taxonomy, pending category and tag suggestions, explicit approval or rejection, classification state, pending file review, and correction lookup. Repeated pending suggestions reuse the original entry. Matching content uses the most recent valid approved correction.
- Portable taxonomy name validation and bounded JSON loading. First-run setup displays the starter taxonomy and imports it only after confirmation. Existing approved taxonomy is reused.
- A read-only preview for immediate children of two selected existing folders. It skips hidden and incomplete-download filenames, checks source identity around hashing, and applies a saved correction or deterministic extension rule. Unknown types, unavailable approvals, and destination conflicts are surfaced for review. Changed files are marked as waiting.
- A PySide6 launcher and preview window with folder pickers, a results table, scan status, and cancellation. Scans and SQLite access run in background jobs. Results are held in memory.
- A selected preview result can be assigned to an approved category and optional subcategory. Ordly verifies the file still matches the preview, saves the choice by content hash, and refreshes the preview. Files with identical contents reuse the correction.
- The desktop stores folder selection in per-user configuration and opens SQLite in the per-user data directory. Folder preferences are replaced atomically.
- Package metadata references the root MIT license. The distribution and command names are retained.

## Verification

On this Linux development host, 29 tests passed and the offscreen desktop test was skipped because PySide6 and platformdirs were unavailable under the default interpreter. The suite covers database upgrades, approval boundaries, scan cancellation, correction reuse and stale files, and folder preferences. The Qt launch, desktop workflow, and target builds remain unverified.

## Planned

- Verify first-run setup, folder selection, results, cancellation, and relaunch with PySide6 on Fedora.
- Add category and tag management and a persistent review workflow.
- Bounded text extraction and local Ollama classification.
- Journaled moves and recovery, followed by background watching and periodic reconciliation.
- Fedora RPM and AppImage builds, followed by Windows and macOS packages and native CI.
