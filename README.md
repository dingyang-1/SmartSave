# Smart Save

Windows-first local file save destination recommendation and organizing assistant.

## Current implementation

This repository is implemented with Python 3.12, Tkinter/ttk and SQLite. It is local-first: no network service, cloud sync, or third-party picker injection is assumed. The app can manage its own save workflow, recommend up to three existing folders from names/history/rules, save without overwriting, and execute confirmed local move/undo operations.

The full product requirements and E2E specification are under `doc/`.

## Run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m smart_save --demo
.\.venv\Scripts\python.exe -m smart_save
```

On Windows, the application data lives under `%LOCALAPPDATA%\SmartSave` rather than inside this repository. Tests use temporary directories and synthetic files only.

## Safety boundaries

- Recommendations are suggestions; the UI does not modify other applications' native pickers.
- Existing files are never overwritten by the default save or move path.
- Directory grants and destination paths are checked before use; symlink/reparse-point traversal is rejected during indexing.
- Moving requires a plan and can be undone while its journal entry is within the configured undo window.
- Content analysis is not automatically enabled by a low-confidence recommendation.

## Known status

The repository is under active implementation. The core data model, SQLite store, tokenization, recommendation, safe local save and journaled move/undo paths have tests. Platform-specific manual tests, packaging, full SDR-C parser matrix and the full E2E matrix are tracked separately and must be marked `NOT RUN` until actually executed on the target Windows environment.
