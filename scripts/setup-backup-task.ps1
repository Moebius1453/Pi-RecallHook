$ErrorActionPreference = 'Stop'

$py     = 'C:\Users\Moebius\AppData\Local\Programs\Python\Python312\python.exe'
$script = 'D:\ClaudecodeMem\main\src\backup.py'
$log    = 'D:\ClaudecodeMem\main\logs\backup.log'
$work   = 'D:\ClaudecodeMem\main'
$name   = 'ClaudecodeMem-AutoBackup'

if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    Write-Output "已移除同名旧任务"
}

# 用 Start-Process 做字节级重定向 —— 走 PowerShell 管道会被按控制台代码页解码，
# 中文日志会烂掉（2026-10-04 踩过）。
$inner = "`$env:PYTHONIOENCODING='utf-8'; Start-Process -FilePath '$py' -ArgumentList '$script','--root','E:\Toolkit\claudecode','--label','auto','--keep','14' -RedirectStandardOutput '$log' -RedirectStandardError '$log.err' -NoNewWindow -Wait"
$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument "-NoProfile -ExecutionPolicy Bypass -Command `"$inner`"" `
    -WorkingDirectory $work

$trigger = New-ScheduledTaskTrigger -Daily -At 12:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger `
    -Settings $settings -Description '每天把记忆系统快照一份到 E 盘（跨物理盘，保留最近 14 份）' | Out-Null

Get-ScheduledTask -TaskName $name | Select-Object TaskName, State | Format-List
(Get-ScheduledTask -TaskName $name).Triggers | Select-Object StartBoundary | Format-List
