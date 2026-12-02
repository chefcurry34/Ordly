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
- The desktop stores folder selection in per-user configuration and opens SQLite in the per-user data directory. Folder preferences are replaced atomically.
- Package metadata references the root MIT license. The distribution and command names are retained.

## Verification

On Fedora 44, all 30 test assertions passed, including the offscreen Qt workflow, using PySide6 6.12.1 and platformdirs 4.14.9 in a temporary environment. The test process then emitted a Qt object-lifetime warning and aborted during interpreter shutdown; this remains unresolved. The native desktop window rendered the first-run setup and scanned an isolated sample JPEG to one proposed destination. The source file remained in place. Target builds remain unverified.

## Planned

- Verify first-run setup, folder selection, results, cancellation, and relaunch with PySide6 on Fedora.
- Add file correction, category and tag management, and a persistent review workflow.
- Bounded text extraction and local Ollama classification.
- Journaled moves and recovery, followed by background watching and periodic reconciliation.
- Fedora RPM and AppImage builds, followed by Windows and macOS packages and native CI.
