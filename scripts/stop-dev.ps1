<#
.SYNOPSIS
    停止 start-dev.ps1 启动的本地开发服务。

.DESCRIPTION
    只停止 start-dev.ps1 记录过 PID 且进程启动时间匹配的 PowerShell 窗口，
    因此不会仅凭端口号终止其他项目。默认也会执行 docker compose down，
    但不会删除 PostgreSQL 数据卷。
#>

[CmdletBinding()]
param(
    # 仅关闭前端/后端终端，不关闭 Docker Compose 数据库。
    [switch]$KeepDatabase
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$statePath = Join-Path $PSScriptRoot ".dev-processes.json"

if (Test-Path $statePath) {
    $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json

    foreach ($terminal in @($state.terminals)) {
        $processId = [int]$terminal.process_id
        $expectedStartTime = [int64]$terminal.start_time_filetime_utc
        $runningProcess = Get-Process -Id $processId -ErrorAction SilentlyContinue

        if ($null -eq $runningProcess) {
            Write-Host "[$($terminal.service)] 进程已经停止。" -ForegroundColor DarkYellow
            continue
        }

        # 防止 Windows 已复用旧 PID 时终止到无关进程。
        if ($runningProcess.StartTime.ToFileTimeUtc() -ne $expectedStartTime) {
            Write-Warning "[$($terminal.service)] PID 已被复用，跳过停止。"
            continue
        }

        Stop-Process -Id $processId -Force
        Write-Host "[$($terminal.service)] 已停止。" -ForegroundColor Green
    }

    Remove-Item -LiteralPath $statePath -Force
}
else {
    Write-Warning "未找到启动状态文件。不会按端口强制停止任何进程。"
    Write-Host "请手动关闭前端和后端所在的 PowerShell 窗口。"
}

if ($KeepDatabase) {
    Write-Host "已保留 Docker 数据库容器。" -ForegroundColor DarkYellow
    exit 0
}

if ($null -eq (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "未找到 Docker，无法停止 Docker Compose。"
}

Write-Host "停止 PostgreSQL + pgvector 容器（数据卷会保留）..." -ForegroundColor Cyan
Push-Location $projectRoot
try {
    docker compose down
}
finally {
    Pop-Location
}
