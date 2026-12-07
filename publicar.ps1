# Gera o site e publica no GitHub Pages.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

python build.py
if ($LASTEXITCODE -ne 0) { throw "Falha ao gerar o site." }

git add -A
git diff --cached --quiet
if ($LASTEXITCODE -eq 0) { Write-Host "Nada mudou; nada a publicar."; exit 0 }

git commit -m "Atualiza conteúdo da exposição"
git push
Write-Host ""
Write-Host "Publicado. Em 1-2 minutos: https://lcmatte.github.io/entre-o-ceu-e-a-terra/"
