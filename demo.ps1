# Telegram Booking Bot — demo launcher (Windows)
# Runs the live Telegram bot if TELEGRAM_BOT_TOKEN is set (in .env or the
# environment); otherwise starts the zero-credential console demo.

if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment..." -ForegroundColor Cyan
    uv venv .venv --python 3.12
    uv pip install -r requirements.txt --python .venv\Scripts\python.exe --link-mode=copy
}

$hasToken = $env:TELEGRAM_BOT_TOKEN -or ((Test-Path ".env") -and (Select-String -Path ".env" -Pattern "^TELEGRAM_BOT_TOKEN=.+" -Quiet))
if ($hasToken) {
    Write-Host "Token found -> starting the live Telegram bot (Ctrl+C to stop)" -ForegroundColor Green
    .venv\Scripts\python.exe -m bot.main
} else {
    Write-Host "No TELEGRAM_BOT_TOKEN -> starting the console demo" -ForegroundColor Yellow
    Write-Host 'Try: "I''d like a haircut tomorrow afternoon"' -ForegroundColor Yellow
    Write-Host ""
    .venv\Scripts\python.exe -m bot.console
}
