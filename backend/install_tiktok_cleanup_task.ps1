$ErrorActionPreference = 'Stop'
$backendPath = Split-Path -Parent $MyInvocation.MyCommand.Path
$flaskPath = Join-Path $backendPath 'venv\Scripts\flask.exe'
if (-not (Test-Path $flaskPath)) {
    throw "Backend virtual environment was not found: $flaskPath"
}

$taskName = 'KhanhMelody TikTok MP4 Cleanup'
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
    throw "Scheduled task '$taskName' already exists. Review it in Task Scheduler before replacing it."
}

$action = New-ScheduledTaskAction `
    -Execute $flaskPath `
    -Argument '--app run:app cleanup-tiktok-videos' `
    -WorkingDirectory $backendPath
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) `
    -RepetitionInterval (New-TimeSpan -Hours 1) `
    -RepetitionDuration (New-TimeSpan -Days 3650)
$principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2)

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Principal $principal `
    -Settings $settings `
    -Description 'Check TikTok publish status and remove MP4 files 24 hours after successful posting.'

Write-Host "Created hourly task '$taskName'. It runs while $env:USERNAME is logged on."
