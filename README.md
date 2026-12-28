# RISE — Rapid Image Similarity Engine

A local, open-source web application for finding exact, visually similar, and semantically related images across any folder tree—with **zero pre-indexing** required.

---

## Quick Start (All Operating Systems)

| OS | Quick Launcher | Manual Launch |
|---|---|---|
| **Windows (CMD)** | Double-click `run.bat` | `python -B app.py` |
| **Windows (PowerShell)** | `.\run.ps1` | `python -B app.py` |
| **Linux** | `./run.sh` (`chmod +x run.sh`) | `python3 -B app.py` |
| **macOS** | Double-click `run.command` or `./run.sh` | `python3 -B app.py` |

Open `http://127.0.0.1:6243` in your browser (launched automatically).

### Optional AI & GPU Setup (Semantic Visual + Text-to-Image)
```bash
pip install -r requirements-ai.txt
```
- **NVIDIA GPU (CUDA):** `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124`
- **AMD / Intel / Any Windows GPU (DirectML):** `pip install torch-directml`

The header status badge automatically shows the detected compute backend (`GPU · CUDA`, `GPU · DirectML`, or `CPU`).

---

## Features

- **Perceptual Visual Search**: Fast multi-threaded 16×16 `pHash` + normalized RGB histogram search across **Balanced**, **Duplicate**, and **Color** modes, with optional 8-way rotation & flip matching.
- **On-the-Fly AI Semantic & Text-to-Image Search**: Search any arbitrary folder using CLIP vision/text embeddings (`openai/clip-vit-base-patch32`) in mini-batches—automatically using GPU acceleration when available.
- **Post-Session AI Refinement**: After any search finishes, re-rank or filter the session's results using a text prompt or semantic visual query without rescanning disk, or scan the full folder with AI.
- **Custom Component GUI**: Inline SVGs (zero emoticons), SVG favicon, custom floating tooltips, custom dropdowns, custom toggle switches, range track fills, toasts, confirmation modal, `Ctrl+V` clipboard paste, native folder picker, and a **Side-by-Side Comparison Lightbox**.
- **Workspace-Clean Bounded Cache**: Runtime SQLite cache (`image_cache.db`) is stored outside the repository in your OS cache directory (`%LOCALAPPDATA%\RISE` on Windows, `~/Library/Caches/RISE` on macOS, `~/.cache/RISE` on Linux) with automatic LRU pruning (`250 MB` / `50,000` entries max).
- **Refresh-Safe Streaming**: Background threads with atomic SSE `snapshot` + incremental streaming preserve progress and results across browser refreshes.

---

## Project Architecture

```text
RISE-Rapid-Image-Similarity-Engine/
├── app.py                     # Application entrypoint & launcher
├── pyproject.toml             # PEP 621 project & pytest configuration
├── run.bat / run.ps1          # Windows CMD & PowerShell launchers
├── run.sh / run.command       # Linux & macOS launchers
├── rise/                      # Modular Flask backend package
│   ├── __init__.py            # App factory (create_app)
│   ├── config.py              # Settings & external OS cache path
│   ├── cache.py               # Bounded SQLite LRU feature/embedding cache
│   ├── image_ops.py           # Alpha-safe RGB, pHash, histograms, calibration
│   ├── ai_engine.py           # Lazy GPU-first CLIP engine
│   ├── jobs.py                # Thread-safe SearchJob & SSE registry
│   ├── scanner.py             # Bounded ThreadPool & batched AI workers
│   └── routes/                # Flask Blueprints (pages, system, search)
├── templates/index.html       # Semantic HTML shell
├── static/
│   ├── css/                   # main.css, components.css
│   └── js/                    # ES modules (main, api, icons, utils, ui/*)
└── tests/test_app.py          # Automated pytest suite
```

---

## Configuration (Environment Variables)

| Variable | Default | Description |
|---|---|---|
| `HOST` | `127.0.0.1` | Bind host |
| `PORT` | `6243` | Server port |
| `AI_MODEL_ID` | `openai/clip-vit-base-patch32` | Hugging Face CLIP model ID |
| `IMAGE_SEARCH_CACHE_DIR` | OS cache dir | Override external cache directory |
| `MAX_CACHE_ENTRIES` | `50000` | Max cached items before LRU eviction |
| `MAX_CACHE_BYTES` | `262144000` (250 MB) | Max cache DB size before LRU eviction |

---

## Testing

```bash
pip install pytest
python -B -m pytest -v
```

---

## Contributing & License

- Contributions are welcome—see [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
- Security disclosures: see [SECURITY.md](SECURITY.md).
- Licensed under the [MIT License](LICENSE).
