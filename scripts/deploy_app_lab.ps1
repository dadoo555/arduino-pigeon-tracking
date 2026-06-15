param(
  [Parameter(Mandatory = $true)]
  [Alias("Host")]
  [string]$UnoQHost,

  [Parameter(Mandatory = $true)]
  [string]$RemoteDir,

  [string]$RestartCommand = "",

  [string]$SourceFile = "app_lab/pigeon_servo_app/main.py"
)

$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$sourcePath = Resolve-Path (Join-Path $repoRoot $SourceFile)
$remoteMain = "$RemoteDir/main.py"
if ($RestartCommand.Trim().Length -eq 0 -and $env:APP_LAB_RESTART_CMD) {
  $RestartCommand = $env:APP_LAB_RESTART_CMD
}

Write-Host "Deploying $sourcePath to ${UnoQHost}:$remoteMain"

ssh $UnoQHost "mkdir -p '$RemoteDir'"
scp "$sourcePath" "${UnoQHost}:$remoteMain"

if ($RestartCommand.Trim().Length -gt 0) {
  Write-Host "Running restart command on $UnoQHost"
  ssh $UnoQHost $RestartCommand
} else {
  Write-Host "Deploy complete. No restart command was provided."
}
