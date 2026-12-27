# Start ApplyBot's own hidden Firefox (background mode).
#
# It runs headless (no window) on its own profile in .firefox_background\, with ApplyBot Live loaded, and works
# through the queue by itself. Your normal Firefox is left alone, and it keeps going while the PC is locked.
# Sites that need a sign-in (Workday, Amazon, Microsoft) still need your own Firefox.
#
# ApplyBot's live_start(background=True) runs this for you. By hand:
#   powershell -ExecutionPolicy Bypass -File tools\start_firefox_background.ps1
# Closing the little console window stops the hidden Firefox.
$ErrorActionPreference = "Stop"
$src = (Resolve-Path (Join-Path $PSScriptRoot "..\applybot\live\extension")).Path
$prof = Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..")).Path ".firefox_background"

if (-not (Get-Command npx -ErrorAction SilentlyContinue)) {
    Write-Host "Node.js is missing. Install it from https://nodejs.org (LTS), then run this again."
    Read-Host "Press Enter to close"; exit 1
}
New-Item -ItemType Directory -Force -Path $prof | Out-Null
Write-Host "ApplyBot background Firefox (profile: $prof)"

# /live/?bg=1 tells the extension it's the background copy, so it opens the queue's pages itself.
npx --yes web-ext@8 run --source-dir $src --firefox-profile $prof --profile-create-if-missing --keep-profile-changes `
    --no-reload --arg="-headless" --start-url "http://127.0.0.1:8765/live/?bg=1"
