$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
Write-Host 'Kise Market Lab | Pesquisa offline sintética | http://127.0.0.1:8765'
& .\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8765 --no-access-log
exit $LASTEXITCODE
