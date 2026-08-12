[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)]
    [ValidateSet("create", "merge", "create-and-merge")]
    [string]$Action,

    [string]$Title,

    [string]$Body,

    [string]$BodyFile,

    [string]$Base = "main",

    [string]$Head,

    [string]$PullRequestUrl,

    [ValidateRange(10, 600)]
    [int]$CheckStartTimeoutSeconds = 120,

    [ValidateRange(1, 5)]
    [int]$TransientRetryAttempts = 3
)

<##
.SYNOPSIS
Create and/or merge a GitHub pull request after reported CI checks pass.

.DESCRIPTION
Uses the authenticated GitHub CLI.  The portable CLI at .tools/bin/gh.exe is
preferred when present; a system-installed gh is accepted as a fallback.
The script never force-pushes, bypasses checks, or merges a pull request whose
reported CI checks fail.  It intentionally uses squash merge and deletes only the
remote feature branch after a successful GitHub merge.
Transient GitHub API failures (HTTP 502/503/504) while watching checks are retried
with a short bounded backoff; any other failure stops the merge.

.EXAMPLE
./scripts/github_pr.ps1 -Action create -Title "feat: add evidence bundle" -Body "Summary and test results"

.EXAMPLE
./scripts/github_pr.ps1 -Action merge -Head feat/evidence-bundle
#>

$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$portableGh = Join-Path $repositoryRoot ".tools\bin\gh.exe"

if (Test-Path -LiteralPath $portableGh) {
    $gh = $portableGh
}
else {
    $installedGh = Get-Command gh -ErrorAction SilentlyContinue
    if ($null -eq $installedGh) {
        throw "未找到 GitHub CLI。请先完成 v0.2.0 阶段 0 的 gh 安装与授权。"
    }
    $gh = $installedGh.Source
}

function Invoke-Gh {
    param([string[]]$Arguments)

    & $gh @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "GitHub CLI 命令失败：gh $($Arguments -join ' ')"
    }
}

function Invoke-GhWithTransientRetry {
    param(
        [string[]]$Arguments,
        [int]$MaxAttempts
    )

    for ($attempt = 1; $attempt -le $MaxAttempts; $attempt++) {
        $output = & $gh @Arguments 2>&1
        if ($LASTEXITCODE -eq 0) {
            return $output
        }

        $message = ($output | Out-String)
        $isTransientApiFailure = $message -match "HTTP (502|503|504)"
        if (-not $isTransientApiFailure -or $attempt -eq $MaxAttempts) {
            throw "GitHub CLI 命令失败：gh $($Arguments -join ' ')`n$message"
        }

        $delaySeconds = 5 * $attempt
        Write-Warning "GitHub API 临时失败，$delaySeconds 秒后重试（$attempt/$MaxAttempts）。"
        Start-Sleep -Seconds $delaySeconds
    }
}

function Get-CurrentBranch {
    $branch = (git -C $repositoryRoot branch --show-current).Trim()
    if (-not $branch) {
        throw "当前不在可提交的 Git 分支上。"
    }
    return $branch
}

function Resolve-PullRequestUrl {
    if ($PullRequestUrl) {
        return $PullRequestUrl
    }

    $resolvedHead = if ($Head) { $Head } else { Get-CurrentBranch }
    $url = (& $gh pr view $resolvedHead --repo Ranzxxx/global-macro-rag --json url --jq .url).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $url) {
        throw "找不到分支 $resolvedHead 对应的 Pull Request。"
    }
    return $url
}

function Create-PullRequest {
    if (-not $Title) {
        throw "创建 Pull Request 时必须提供 -Title。"
    }
    if (-not $Body -and -not $BodyFile) {
        throw "创建 Pull Request 时必须提供 -Body 或 -BodyFile。"
    }
    if ($BodyFile -and -not (Test-Path -LiteralPath $BodyFile)) {
        throw "-BodyFile 指向的文件不存在：$BodyFile"
    }

    $resolvedHead = if ($Head) { $Head } else { Get-CurrentBranch }
    $arguments = @(
        "pr", "create",
        "--repo", "Ranzxxx/global-macro-rag",
        "--base", $Base,
        "--head", $resolvedHead,
        "--title", $Title
    )
    if ($BodyFile) {
        $arguments += @("--body-file", (Resolve-Path -LiteralPath $BodyFile))
    }
    else {
        $arguments += @("--body", $Body)
    }
    if ($PSCmdlet.ShouldProcess("$resolvedHead -> $Base", "Create GitHub pull request")) {
        return (Invoke-Gh -Arguments $arguments | Select-Object -Last 1).Trim()
    }
    return "https://github.com/Ranzxxx/global-macro-rag/compare/${Base}...${resolvedHead}?expand=1"
}

function Merge-PullRequest {
    param([string]$Url)

    if ($PSCmdlet.ShouldProcess($Url, "Wait for reported CI checks")) {
        $deadline = (Get-Date).AddSeconds($CheckStartTimeoutSeconds)
        $checkCount = 0
        do {
            $rawCount = (& $gh pr view $Url --repo Ranzxxx/global-macro-rag --json statusCheckRollup --jq ".statusCheckRollup | length").Trim()
            if ($LASTEXITCODE -ne 0) {
                throw "无法读取 Pull Request 的 CI checks。"
            }
            $checkCount = [int]$rawCount
            if ($checkCount -gt 0) {
                break
            }
            Start-Sleep -Seconds 5
        } while ((Get-Date) -lt $deadline)

        if ($checkCount -eq 0) {
            throw "Pull Request 在 $CheckStartTimeoutSeconds 秒内未报告任何 CI check，拒绝自动合并。"
        }
        Invoke-GhWithTransientRetry -Arguments @("pr", "checks", $Url, "--repo", "Ranzxxx/global-macro-rag", "--watch") -MaxAttempts $TransientRetryAttempts
    }
    if ($PSCmdlet.ShouldProcess($Url, "Squash merge and delete remote feature branch")) {
        Invoke-Gh -Arguments @("pr", "merge", $Url, "--repo", "Ranzxxx/global-macro-rag", "--squash", "--delete-branch")
    }
}

if ($Action -eq "create") {
    Create-PullRequest
    exit 0
}

if ($Action -eq "merge") {
    Merge-PullRequest -Url (Resolve-PullRequestUrl)
    exit 0
}

$createdUrl = Create-PullRequest
Merge-PullRequest -Url $createdUrl
