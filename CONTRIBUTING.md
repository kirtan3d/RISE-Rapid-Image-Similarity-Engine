# Contributing to RISE — Rapid Image Similarity Engine

Thank you for your interest in contributing. All contributions—bug fixes, UX improvements, documentation updates, and new features—are welcome.

## Development Setup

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
   # Optional: AI Semantic & Text-to-Image dependencies
   pip install -r requirements-ai.txt
   ```
4. Run the test suite:
   ```bash
   pytest -v
   ```

## Guidelines

- Keep runtime caches and model downloads **outside** the repository workspace (`get_app_cache_dir()`).
- Use custom inline SVGs instead of Unicode emoticons in the UI and structured text prefixes in backend logs.
- Use custom-styled UI components rather than native browser `alert()`, `confirm()`, `title=` tooltips, or `<select>` elements.
- Add or update unit/integration tests in `tests/test_app.py` for any backend behavior changes.
- Keep pull requests focused and concise.
