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
    # The onefile bootloader can outlive its child GUI process.
    $bootloader = Start-Process -FilePath $exe -WorkingDirectory $Target -PassThru
    $initial = Wait-LauncherWindow
    Write-Host "INSTALLED LAUNCHER WINDOW PASSED: $($initial.Id)"
    $oldProcesses = @(Get-LauncherProcesses)
    $oldIds = @($oldProcesses | ForEach-Object { $_.Id })
    $env:SPARKY_QA_INSTALLER = $installerPath
    $env:SPARKY_QA_EXE = $exe
    $env:SPARKY_QA_TARGET = $Target
    if ($bootloader.Id -notin $oldIds) { throw 'Original launcher process is missing before handoff' }
    $env:SPARKY_QA_PID = [string]$bootloader.Id
    Write-Host "Waiting for root launcher PID $($bootloader.Id); GUI PID $($initial.Id); installed PIDs: $oldIds"
    # Exercise the production Python handoff using Windows PowerShell 5.1,
    # not test_mode. The installer is the actual newly built Inno Setup EXE.
    python -c "import os; from self_updater import hand_off_to_installer; print(hand_off_to_installer(os.environ['SPARKY_QA_INSTALLER'], os.environ['SPARKY_QA_EXE'], os.environ['SPARKY_QA_TARGET'], process_id=int(os.environ['SPARKY_QA_PID']), ready_timeout=20))"
    if ($LASTEXITCODE -ne 0) { throw 'Production updater handoff failed' }
    # Let the GUI and its parent exit naturally. Forcing the parent to stop
    # while the GUI is shutting down races with installer replacement.
    $initial.Refresh()
    $closeRequested = $initial.CloseMainWindow()
    if (!$closeRequested) {
        throw 'Installed GUI rejected CloseMainWindow; check for blocking modal dialogs'
    }
    $deadline = (Get-Date).AddSeconds(75)
    do {
        $remaining = @(Get-LauncherProcesses | Where-Object { $_.Id -in $oldIds })
        if ($remaining.Count -eq 0) { break }
        Start-Sleep -Milliseconds 250
    } while ((Get-Date) -lt $deadline)
    if ($remaining.Count -ne 0) { throw "Original launcher processes did not exit: $($remaining.Id)" }
    Write-Host 'Original launcher processes exited'
    $restarted = Wait-LauncherWindow -ExcludedIds $oldIds
    $deadline = (Get-Date).AddSeconds(15)
    do {
        if ((Test-Path -LiteralPath $helperLog) -and
            (Select-String -LiteralPath $helperLog -SimpleMatch 'Helper finished. Success=' -Quiet)) { break }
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
    $installerLog = "$helperLog.installer.log"
    if (Test-Path -LiteralPath $installerLog) {
        Write-Host '=== Inno Setup update log (tail) ==='
        Get-Content -LiteralPath $installerLog -Tail 100 | Write-Host
    }
    foreach ($proc in @(Get-LauncherProcesses)) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 1
}
