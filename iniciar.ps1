# Abre o UpaBuild como janela de aplicativo (sem barra de navegador).
# Feche esta janela do PowerShell para desligar o painel.
$raiz = Split-Path -Parent $MyInvocation.MyCommand.Path
$url = "http://localhost:8420"

$navegador = @(
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

# Espera o servidor responder e só então abre a janela
$abrir = if ($navegador) { "Start-Process '$navegador' -ArgumentList '--app=$url','--window-size=1600,900'" } else { "Start-Process '$url'" }
$espera = "for (`$i = 0; `$i -lt 60; `$i++) { try { Invoke-WebRequest '$url/api/builds' -UseBasicParsing -TimeoutSec 1 | Out-Null; break } catch { Start-Sleep -Milliseconds 500 } }; $abrir"
Start-Process powershell -WindowStyle Hidden -ArgumentList "-NoProfile", "-Command", $espera

& "$raiz\backend\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir "$raiz\backend" --port 8420
