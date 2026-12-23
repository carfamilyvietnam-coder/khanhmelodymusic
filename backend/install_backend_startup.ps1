$ErrorActionPreference = 'Stop'

$projectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $projectDir 'venv\Scripts\python.exe'
$taskName = 'KhanhMelody Backend'

if (-not (Test-Path $python)) {
    throw "Backend Python not found: $python. Run setup.ps1 first."
}

& $python -c 'import waitress'
if ($LASTEXITCODE -ne 0) {
    throw 'Waitress is not installed in the backend virtual environment. Run setup.ps1 first.'
}

$action = New-ScheduledTaskAction `
    -Execute $python `
    -Argument '-u -m waitress --listen=0.0.0.0:8882 run:app' `
    -WorkingDirectory $projectDir
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal `
    -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) `
    -LogonType S4U `
    -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 10 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries

try {
    Register-ScheduledTask `
        -TaskName $taskName `
        -Action $action `
        -Trigger $trigger `
        -Principal $principal `
        -Settings $settings `
        -Description 'Runs the KhanhMelody backend in the background when Windows starts.' `
        -Force | Out-Null
    Write-Output 'Configured the backend to start when Windows boots.'
} catch {
    $existingTask = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if (-not $existingTask) {
        throw "Could not register the startup task. Run this script as Administrator. $($_.Exception.Message)"
    }

    $logonTrigger = New-ScheduledTaskTrigger -AtLogOn
    try {
        Set-ScheduledTask `
            -TaskName $taskName `
            -Action $action `
            -Trigger $logonTrigger `
            -Settings $settings `
            -ErrorAction Stop | Out-Null
    } catch {
        Set-ScheduledTask -TaskName $taskName -Action $action -ErrorAction Stop | Out-Null
        Write-Warning 'Windows denied changing task settings; the existing sign-in trigger was kept. Run this script as Administrator to start before sign-in.'
    }
    Write-Warning 'The backend will start in the background after this Windows account signs in. Run this script as Administrator to start at system boot.'
}

Start-ScheduledTask -TaskName $taskName
Write-Output "Installed and started the '$taskName' startup task."
