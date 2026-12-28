# RISE (Rapid Image Similarity Engine)

<p align="center">
  <img src="media/demo.gif" alt="RISE live search demo — 600 images scanned, matches streaming in" width="840">
</p>

> **600 images scanned in ~5 seconds on 2 CPU cores — no index, matches stream in as workers run.**

RISE finds exact duplicates, visually similar images, and semantic matches across any local folder tree without building an upfront index. Drop in a reference image or type a text description, point it at a directory, and matches stream into the browser as workers scan the files.

![License](https://img.shields.io/badge/license-MIT-green) ![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![AI](https://img.shields.io/badge/AI-CLIP%20optional-orange)

## Quick start

| OS | Launcher | Manual command |
|---|---|---|
| **Windows (CMD)** | `run.bat` | `python -B app.py` |
| **Windows (PowerShell)** | `.\run.ps1` | `python -B app.py` |
| **Linux** | `./run.sh` (`chmod +x run.sh`) | `python3 -B app.py` |
| **macOS** | `run.command` or `./run.sh` | `python3 -B app.py` |

The launcher opens `http://127.0.0.1:6243` once the local server binds.

To turn on AI Semantic, AI Hybrid, and Text AI modes, install the optional model dependencies:

```bash
pip install -r requirements-ai.txt
```

If you have a GPU, install the matching PyTorch backend so `AI Hybrid` becomes the default mode automatically:

- NVIDIA CUDA: `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124`
- Windows DirectML (AMD, Intel, or NVIDIA): `pip install torch-directml`

The header chip reports whether inference runs on `GPU` or `CPU`. CLIP weights (`openai/clip-vit-base-patch32`) download on first AI search into your Hugging Face hub cache (`~/.cache/huggingface/hub` on Linux/macOS or `%USERPROFILE%\.cache\huggingface\hub` on Windows, overridable via `HF_HUB_CACHE` or `HF_HOME`).

## How search modes work

Perceptual modes compare a 16x16 `pHash` and normalized RGB histograms across worker threads. `Balanced` weights structure at 65% and color at 35%, `Duplicate` shifts that to 85% / 15% for exact and resized copies, and `Color` flips it to 35% / 65% for palette matching. Turning on rotation and flip checks tests all 8 orientations per candidate.

AI modes batch images through CLIP on the fly. `AI Semantic` scores image or text similarity directly, while `AI Hybrid` blends 45% `pHash`, 15% color, and 40% CLIP similarity. Once a scan ends, the post-session bar lets you re-rank the matched set with a text prompt or visual query without touching disk again.

While a scan runs, the live log drawer opens automatically with `hh:mm:ss` timestamps and closes when the job finishes, leaving the grid unobstructed. Browser refreshes reconnect to the active job via an atomic SSE snapshot.

## Cache and workspace layout

Cached perceptual features and CLIP embeddings live outside the repository in a bounded SQLite LRU database (`image_cache.db`), capped at 250 MB or 50,000 entries by default:

- Windows: `%LOCALAPPDATA%\RISE`
- macOS: `~/Library/Caches/RISE`
- Linux: `$XDG_CACHE_HOME/RISE` or `~/.cache/RISE`

```text
RISE-Rapid-Image-Similarity-Engine/
├── app.py                     Entrypoint and browser launcher
├── pyproject.toml             Project metadata and pytest config
├── run.bat / run.ps1          Windows launchers
├── run.sh / run.command       Linux and macOS launchers
├── rise/
│   ├── __init__.py            Flask app factory
│   ├── config.py              Environment settings and OS cache path
│   ├── cache.py               SQLite LRU cache for features and embeddings
│   ├── image_ops.py           RGB normalization, pHash, histograms, scoring
│   ├── ai_engine.py           Lazy-loaded CLIP vision and text encoder
│   ├── jobs.py                Thread-safe job state and SSE formatting
│   ├── scanner.py             ThreadPool perceptual and batched AI workers
│   └── routes/                Flask blueprints (pages, system, search)
├── templates/index.html       Application shell
├── static/
│   ├── css/                   main.css, components.css
│   └── js/                    ES modules (main, api, icons, utils, ui/*)
└── tests/test_app.py          Pytest suite
```

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `HOST` | `127.0.0.1` | Server bind address |
| `PORT` | `6243` | Server port |
| `AI_MODEL_ID` | `openai/clip-vit-base-patch32` | Hugging Face CLIP model ID |
| `IMAGE_SEARCH_CACHE_DIR` | OS cache directory | Custom directory for `image_cache.db` |
| `MAX_CACHE_ENTRIES` | `50000` | Maximum cached rows before LRU eviction |
| `MAX_CACHE_BYTES` | `262144000` | Maximum cache file size in bytes |

## Running tests

```bash
pip install pytest
python -B -m pytest -v
```

## Contributing and security

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request, and [SECURITY.md](SECURITY.md) to report a vulnerability privately. Licensed under the [MIT License](LICENSE).
