<#
.SYNOPSIS
    一键启动 Global Macro Research Assistant 的本地开发环境。

.DESCRIPTION
    该脚本会：
    1. 启动 Docker Compose 中的 PostgreSQL + pgvector；
    2. 在独立 PowerShell 窗口启动 FastAPI（端口 8000）；
    3. 在独立 PowerShell 窗口启动 Next.js（端口 3000）。

    已经在监听的端口不会重复启动，避免生成多个开发服务器进程。
#>

[CmdletBinding()]
param(
    # 已经单独启动数据库时，可跳过 Docker Compose。
    [switch]$SkipDocker
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$frontendRoot = Join-Path $projectRoot "frontend"
$environmentName = "global-macro-rag"
$statePath = Join-Path $PSScriptRoot ".dev-processes.json"
$startedTerminals = @()

function Test-CommandAvailable {
    param([string]$Name)

    return $null -ne (Get-Command $Name -ErrorAction SilentlyContinue)
}

function Test-PortInUse {
    param([int]$Port)

    return $null -ne (
        Get-NetTCPConnection `
            -LocalPort $Port `
            -State Listen `
            -ErrorAction SilentlyContinue |
        Select-Object -First 1
    )
}

function Start-DevelopmentTerminal {
    param(
        [string]$Title,
        [string]$WorkingDirectory,
        [string]$Command
    )

    # 单引号在 PowerShell 字符串中需要写成两个单引号。
    $escapedDirectory = $WorkingDirectory.Replace("'", "''")
    $windowCommand = @"
`$Host.UI.RawUI.WindowTitle = '$Title'
Set-Location -LiteralPath '$escapedDirectory'
$Command
"@

    return Start-Process `
        -FilePath "powershell.exe" `
        -WorkingDirectory $WorkingDirectory `
        -ArgumentList @("-NoExit", "-Command", $windowCommand) `
        -PassThru
}

if (-not (Test-CommandAvailable "docker")) {
    throw "未找到 Docker。请先启动 Docker Desktop，再重新运行此脚本。"
}

if (-not (Test-CommandAvailable "conda")) {
    throw "未找到 conda。请从 Anaconda PowerShell Prompt 运行此脚本。"
}

if (-not (Test-CommandAvailable "npm")) {
    throw "未找到 npm。请确认 Node.js 已安装且已加入 PATH。"
}

if (-not (Test-Path (Join-Path $frontendRoot "package.json"))) {
    throw "未找到 frontend/package.json，无法启动 Next.js。"
}

Write-Host "项目目录：$projectRoot" -ForegroundColor DarkGray

if (-not $SkipDocker) {
    Write-Host "[1/3] 启动 PostgreSQL + pgvector..." -ForegroundColor Cyan
    Push-Location $projectRoot
    try {
        docker compose up -d
    }
    finally {
        Pop-Location
    }
}
else {
    Write-Host "[1/3] 已跳过 Docker Compose。" -ForegroundColor DarkYellow
}

if (Test-PortInUse 8000) {
    Write-Host "[2/3] 后端已在 http://127.0.0.1:8000 运行，跳过启动。" -ForegroundColor DarkYellow
}
else {
    Write-Host "[2/3] 在新窗口启动 FastAPI..." -ForegroundColor Cyan
    $backendTerminal = Start-DevelopmentTerminal `
        -Title "Global Macro API" `
        -WorkingDirectory $projectRoot `
        -Command "conda run --no-capture-output -n $environmentName python -m uvicorn backend.app.main:app --reload"
    $startedTerminals += [pscustomobject]@{
        service = "backend"
        process_id = $backendTerminal.Id
        start_time_filetime_utc = $backendTerminal.StartTime.ToFileTimeUtc()
    }
}

if (Test-PortInUse 3000) {
    Write-Host "[3/3] 前端已在 http://localhost:3000 运行，跳过启动。" -ForegroundColor DarkYellow
}
else {
    Write-Host "[3/3] 在新窗口启动 Next.js..." -ForegroundColor Cyan
    $frontendTerminal = Start-DevelopmentTerminal `
        -Title "Global Macro Frontend" `
        -WorkingDirectory $frontendRoot `
        -Command "npm run dev"
    $startedTerminals += [pscustomobject]@{
        service = "frontend"
        process_id = $frontendTerminal.Id
        start_time_filetime_utc = $frontendTerminal.StartTime.ToFileTimeUtc()
    }
}

if ($startedTerminals.Count -gt 0) {
    [pscustomobject]@{
        project_root = $projectRoot
        started_at = (Get-Date).ToUniversalTime().ToString("o")
        terminals = $startedTerminals
    } | ConvertTo-Json | Set-Content -LiteralPath $statePath -Encoding utf8
    Write-Host "已记录本次启动的终端 PID，可使用 stop-dev.ps1 安全停止。" -ForegroundColor DarkGray
}
elseif (Test-Path $statePath) {
    # 本次没有启动新进程时，旧记录可能已经失效，避免 stop 脚本误判。
    Remove-Item -LiteralPath $statePath -Force
}

Write-Host "`n启动命令已发出。" -ForegroundColor Green
Write-Host "前端：http://localhost:3000"
Write-Host "后端文档：http://127.0.0.1:8000/docs"
Write-Host "停止本次脚本启动的服务：.\scripts\stop-dev.ps1"
