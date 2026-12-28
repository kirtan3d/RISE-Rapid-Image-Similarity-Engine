# RISE — Rapid Image Similarity Engine – PowerShell launcher
$env:PYTHONDONTWRITEBYTECODE = "1"
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  RISE — Rapid Image Similarity Engine" -ForegroundColor Cyan
Write-Host "  http://localhost:6243" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] Python not found. Install Python 3.10+ from https://python.org" -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

python -B -c "import flask, flask_cors, PIL, imagehash, numpy" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "`nInstalling dependencies..." -ForegroundColor Yellow
    pip install -r requirements.txt --quiet
}

Write-Host "`nStarting server... (Press Ctrl+C to stop)`n" -ForegroundColor Green
python -B app.py
