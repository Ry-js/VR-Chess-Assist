# Build ChessAssist-Setup.exe. Run from anywhere.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Dist = Join-Path $Root "dist"
$Build = Join-Path $Root "build"
$Stockfish = Join-Path $env:LOCALAPPDATA "ChessAssist\bin\stockfish.exe"
$Icon = Join-Path $Root "chess_assist\chess_king.ico"
if (-not (Test-Path $Stockfish)) {
    throw "Stockfish was not found at $Stockfish"
}
if (-not (Test-Path $Icon)) {
    throw "Chess king icon was not found at $Icon"
}

Set-Location $Root
python -m PyInstaller --noconfirm --clean --windowed --name ChessAssist --onedir `
    --icon "$Icon" `
    --add-data "chess_assist\chess_king.ico;chess_assist" `
    --add-data "chess_assist\piece_shapes.npz;chess_assist" `
    --add-data "chess_assist\piece_templates.npz;chess_assist" `
    --add-data "chess_assist\piece_templates_2d.npz;chess_assist" `
    --add-binary "$Stockfish;." `
    --hidden-import chess `
    --hidden-import PIL `
    --hidden-import cv2 `
    --hidden-import numpy `
    --hidden-import chess_assist.recognizer `
    --hidden-import chess_assist.gui `
    --hidden-import chess_assist.updates `
    --hidden-import certifi `
    run_app.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed to build Chess Assist." }

$AppDir = Join-Path $Dist "ChessAssist"
if (-not (Test-Path (Join-Path $AppDir "ChessAssist.exe"))) {
    throw "ChessAssist.exe was not produced."
}

$Payload = Join-Path $Dist "ChessAssist-payload.zip"
if (Test-Path $Payload) { Remove-Item $Payload -Force }
Compress-Archive -Path (Join-Path $AppDir "*") -DestinationPath $Payload -CompressionLevel Fastest

python -m PyInstaller --noconfirm --clean --windowed --onefile --name ChessAssist-Setup `
    --icon "$Icon" `
    --add-data "$Payload;." `
    (Join-Path $Root "installer\setup_chess_assist.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed to build the setup program." }

$Setup = Join-Path $Dist "ChessAssist-Setup.exe"
if (-not (Test-Path $Setup)) { throw "ChessAssist-Setup.exe was not produced." }
Write-Output $Setup
