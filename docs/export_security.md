# Export Security & CSV Formula-Injection Protection

- **Zero-Disk Streaming:** API exports stream directly from memory via FastAPI `StreamingResponse` with sanitized `Content-Disposition` filenames (`edxso_run_<id>.csv` / `.json`).
- **CSV Formula-Injection Neutralization (`sanitize_csv_cell`):**
  - Applied **only** during CSV serialization (never mutates DB rows or JSON exports).
  - Numeric and boolean fields are preserved as-is.
  - Any text value starting with `=`, `+`, `-`, `@`, `\t`, `\r`—or starting with whitespace/control characters followed by `=`, `+`, `-`, `@`—is prefixed with a single quote (`'`).
- **CLI Overwrite Protection:** `edxso export` refuses to overwrite existing files unless `--overwrite` is explicitly passed.
