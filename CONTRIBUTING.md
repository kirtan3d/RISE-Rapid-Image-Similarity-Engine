# Contributing to RISE

Bug fixes, UX improvements, docs edits, and feature pull requests are welcome. Keep changes focused on one problem per PR.

## Local setup

1. Fork and clone the repository:
   ```bash
   git clone https://github.com/<your-username>/RISE-Rapid-Image-Similarity-Engine.git
   cd RISE-Rapid-Image-Similarity-Engine
   ```
2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   # Windows PowerShell
   .\.venv\Scripts\Activate.ps1
   # macOS / Linux
   source .venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt pytest
   # Optional AI and GPU dependencies
   pip install -r requirements-ai.txt
   ```
4. Run the test suite:
   ```bash
   python -B -m pytest -v
   ```

## Conventions

Keep runtime caches and model downloads outside the repository workspace using `get_app_cache_dir()`.

Use inline SVGs instead of emoji in the UI, and keep plain structured prefixes (`[START]`, `[DONE]`, `[WARN]`) in server logs. Build interactive controls with custom components instead of native browser `alert()`, `confirm()`, `title=` tooltips, or `<select>` elements, and add or update tests in `tests/test_app.py` whenever backend behavior changes.
