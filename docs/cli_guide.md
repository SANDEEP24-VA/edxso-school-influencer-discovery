# CLI Guide (`backend/app/cli.py`)

Run from `backend/` via `python -m app.cli <command>` (or `edxso <command>` after `pip install -e .`).

## Commands
- `python -m app.cli doctor` — Check Python, SQLite WAL, `sentence-transformers`, Ollama/Qwen3, and provider status.
- `python -m app.cli import --file <path> --original-source <src> --authorization-basis <auth> --permitted-use <use>`
- `python -m app.cli run --phrase "K12 B2B Sales" --source-mode demo`
- `python -m app.cli status <run_id>`
- `python -m app.cli posts <run_id>`
- `python -m app.cli people <run_id>`
- `python -m app.cli analyze <run_id>`
- `python -m app.cli rank <run_id>`
- `python -m app.cli results <run_id>`
- `python -m app.cli export <run_id> --format csv --output results.csv`
- `python -m app.cli retry <run_id>`
