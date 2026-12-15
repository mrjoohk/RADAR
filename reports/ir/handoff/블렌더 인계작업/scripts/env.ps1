# Environment for the irsim asset tools. Dot-source it in each new PowerShell window:
#   . .\scripts\env.ps1
# Paths outside this project are read-only (RADAR repository, Blender folder).
$AIWS = "K:\01.workspace\AI_workspace"
$env:IRSIM_RADAR = "$AIWS\RADAR"
$env:IRSIM_BLENDER = "$AIWS\tools\blender-5.3.1-windows-x64\blender.exe"
$env:PYTHONPATH = "$env:IRSIM_RADAR\src"
$env:PYTHONIOENCODING = "utf-8"
$IRDB = "$env:IRSIM_RADAR\data\materials"
$IRCAT = "$AIWS\tools\irsim_materials.json"
foreach ($p in @($env:IRSIM_BLENDER, $IRDB, $IRCAT)) {
    if (-not (Test-Path $p)) { Write-Warning "not found: $p" }
}
Write-Host "IRSIM_BLENDER = $env:IRSIM_BLENDER"
Write-Host "IRDB          = $IRDB"
