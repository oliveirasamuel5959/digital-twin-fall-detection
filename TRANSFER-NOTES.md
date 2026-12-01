# Domain contract implementation changes

These files were developed in the isolated contract slice after the plan's reset scope was approved. The application package and tests are additive; no existing `digitaltwin` code or user documents were touched.

Files:
- `src/fall_detection/__init__.py`
- `src/fall_detection/schemas/__init__.py`
- `src/fall_detection/schemas/_common.py`
- `src/fall_detection/schemas/telemetry.py`
- `src/fall_detection/schemas/session.py`
- `src/fall_detection/schemas/derived.py`
- `tests/unit/conftest.py`
- `tests/unit/test_schemas.py`

The schema tests and Ruff passed in the source worktree. Full-suite testing there passed with the isolated PostgreSQL test DB running.

No user files or plan files are included.
