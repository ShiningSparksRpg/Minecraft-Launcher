param(
    [Parameter(Mandatory=$true)][string]$Target,
    [Parameter(Mandatory=$true)][string]$Installer,
    [Parameter(Mandatory=$true)][string]$Version
)
$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path (Join-Path $Target 'SparkyLauncher.exe')).Path
$installerPath = (Resolve-Path $Installer).Path
$helperLog = Join-Path (Split-Path -Parent $installerPath) 'update-powershell.log'
$expectedHash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash

function Get-LauncherProcesses {
    @(Get-Process -Name 'SparkyLauncher' -ErrorAction SilentlyContinue | Where-Object {
        $_.Path -eq $exe
    })
}
function Wait-LauncherWindow {
    param([int[]]$ExcludedIds = @())
    $deadline = (Get-Date).AddSeconds(75)
    do {
        $windows = @(Get-LauncherProcesses | Where-Object {
            $_.Id -notin $ExcludedIds -and $_.MainWindowHandle -ne 0 -and
            $_.MainWindowTitle -eq "Sparky Launcher v. $Version"
        })
        if ($windows.Count -gt 0) { return $windows[0] }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    throw "Installed executable did not open the expected launcher window (v. $Version)"
}

try {
    if (@(Get-LauncherProcesses).Count -ne 0) { throw 'Unexpected pre-existing QA launcher process' }
    Remove-Item -LiteralPath $helperLog -ErrorAction SilentlyContinue
    Start-Process -FilePath $exe -WorkingDirectory $Target | Out-Null
    $initial = Wait-LauncherWindow
    Write-Host "INSTALLED LAUNCHER WINDOW PASSED: $($initial.Id)"
    $oldProcesses = @(Get-LauncherProcesses)
    $oldIds = @($oldProcesses | ForEach-Object { $_.Id })
    $env:SPARKY_QA_INSTALLER = $installerPath
    $env:SPARKY_QA_EXE = $exe
    $env:SPARKY_QA_TARGET = $Target
    $env:SPARKY_QA_PID = [string]$initial.Id
    # Exercise the production Python handoff using Windows PowerShell 5.1,
    # not test_mode. The installer is the actual newly built Inno Setup EXE.
    python -c "import os; from self_updater import hand_off_to_installer; print(hand_off_to_installer(os.environ['SPARKY_QA_INSTALLER'], os.environ['SPARKY_QA_EXE'], os.environ['SPARKY_QA_TARGET'], process_id=int(os.environ['SPARKY_QA_PID']), ready_timeout=20))"
    if ($LASTEXITCODE -ne 0) { throw 'Production updater handoff failed' }
    # Close the QA instance only, simulating the launcher exiting after READY.
    # End the bootloader as well if still running, without touching other paths.
    $null = $initial.CloseMainWindow()
    Start-Sleep -Seconds 2
    foreach ($old in @(Get-LauncherProcesses | Where-Object { $_.Id -in $oldIds })) {
        Stop-Process -Id $old.Id -Force -ErrorAction SilentlyContinue
    }
    $restarted = Wait-LauncherWindow -ExcludedIds $oldIds
    $deadline = (Get-Date).AddSeconds(15)
    do {
        if ((Test-Path -LiteralPath $helperLog) -and
            (Select-String -LiteralPath $helperLog -SimpleMatch 'Helper finished. Success=True' -Quiet)) { break }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    if (!(Test-Path -LiteralPath $helperLog)) { throw 'Updater execution log missing' }
    Get-Content -LiteralPath $helperLog
    foreach ($entry in @('Helper started:', 'Installer completed successfully:', 'Launcher restarted:', 'Helper finished. Success=True')) {
        if (!(Select-String -LiteralPath $helperLog -SimpleMatch $entry -Quiet)) {
            throw "Updater log missing: $entry"
        }
    }
    if ((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $expectedHash) {
        throw 'Reinstalled launcher hash mismatch'
    }
    Write-Host "PRODUCTION UPDATER REINSTALL AND RESTART PASSED: $($restarted.Id)"
} finally {
    if (Test-Path -LiteralPath $helperLog) { Get-Content -LiteralPath $helperLog | Write-Host }
    foreach ($proc in @(Get-LauncherProcesses)) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 1
}
