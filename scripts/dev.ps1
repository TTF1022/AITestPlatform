# 本机开发：同时启动后端 API、Celery Worker、前端 Vite。Ctrl+C 一并停止。
# 用法: .\scripts\dev.ps1 [-Beat]
# 若执行策略拦截: powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1
# MySQL / Redis / Milvus 需事先在 deploy/ 执行 docker compose up -d。

param(
    [switch]$Beat,
    [switch]$Help
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

function Show-Usage {
    Write-Host @"
用法: .\scripts\dev.ps1 [-Beat]

同时启动后端 API (http://127.0.0.1:8000)、Celery Worker、前端 Vite (http://127.0.0.1:5173)。
Ctrl+C 会一并停止。-Beat 额外启动 Celery Beat。Worker 使用 --pool=solo。

若执行策略拦截: powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1

MySQL / Redis / Milvus 需事先在 deploy/ 执行 docker compose up -d。
"@
}

if ($Help) {
    Show-Usage
    exit 0
}

function Fail([string]$Message) {
    Write-Host $Message
    exit 1
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Fail "未找到 uv，请先安装: https://docs.astral.sh/uv/"
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Fail "未找到 npm，请先安装 Node.js"
}
if (-not (Test-Path (Join-Path $Root "backend\.env"))) {
    Fail "缺少 backend\.env，请先执行: copy backend\.env.example backend\.env"
}

$script:stopping = $false
$script:procs = New-Object System.Collections.Generic.List[object]
$script:subs = New-Object System.Collections.Generic.List[object]
$queue = New-Object System.Collections.Concurrent.ConcurrentQueue[string]

function Stop-DevProcesses {
    if ($script:stopping) { return }
    $script:stopping = $true
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    foreach ($item in $script:procs) {
        $proc = $item.Proc
        if (-not $proc.HasExited) {
            & taskkill.exe /T /F /PID $proc.Id 2>$null | Out-Null
        }
    }
    $ErrorActionPreference = $prev
}

function Start-DevProcess([string]$Tag, [string]$Dir, [string[]]$Command) {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = "cmd.exe"
    $psi.WorkingDirectory = $Dir
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $quoted = foreach ($part in $Command) {
        if ($part -match '[\s"]') {
            '"' + ($part -replace '"', '\"') + '"'
        } else {
            $part
        }
    }
    $psi.Arguments = "/c " + ($quoted -join " ")
    $psi.EnvironmentVariables["PYTHONUNBUFFERED"] = "1"

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    [void]$proc.Start()

    $md = @{ Queue = $queue; Tag = $Tag }
    $handler = {
        if ($null -ne $EventArgs.Data) {
            $payload = $Event.MessageData
            $payload.Queue.Enqueue(("[{0}] {1}" -f $payload.Tag, $EventArgs.Data))
        }
    }
    $script:subs.Add((Register-ObjectEvent -InputObject $proc -EventName OutputDataReceived -MessageData $md -Action $handler))
    $script:subs.Add((Register-ObjectEvent -InputObject $proc -EventName ErrorDataReceived -MessageData $md -Action $handler))
    $proc.BeginOutputReadLine()
    $proc.BeginErrorReadLine()
    $script:procs.Add([pscustomobject]@{ Tag = $Tag; Proc = $proc })
}

$backend = Join-Path $Root "backend"
$frontend = Join-Path $Root "frontend"
$exitCode = 0

try {
    Start-DevProcess "api" $backend @(
        "uv", "run", "uvicorn", "app.main:app", "--reload", "--host", "0.0.0.0", "--port", "8000"
    )
    Start-DevProcess "worker" $backend @(
        "uv", "run", "celery", "-A", "app.tasks.celery_app", "worker", "-l", "info", "--pool=solo", "-Q", "ui,celery"
    )
    if ($Beat) {
        Start-DevProcess "beat" $backend @(
            "uv", "run", "celery", "-A", "app.tasks.celery_app", "beat", "-l", "info"
        )
    }
    Start-DevProcess "web" $frontend @("npm", "run", "dev")

    Write-Host "已启动。前端 http://127.0.0.1:5173  API http://127.0.0.1:8000  Ctrl+C 停止。"

    while ($true) {
        $line = $null
        while ($queue.TryDequeue([ref]$line)) {
            Write-Host $line
        }
        foreach ($item in $script:procs) {
            if ($item.Proc.HasExited -and -not $script:stopping) {
                $code = $item.Proc.ExitCode
                Write-Host "[$($item.Tag)] 已退出 (code $code)，正在停止其余进程..."
                if ($code -ne 0) { $exitCode = $code } else { $exitCode = 1 }
                break
            }
        }
        if ($exitCode -ne 0) { break }
        Start-Sleep -Milliseconds 200
    }
} finally {
    Stop-DevProcesses
    foreach ($sub in $script:subs) {
        Unregister-Event -SubscriptionId $sub.Id -ErrorAction SilentlyContinue
        if ($sub.Action) {
            Remove-Job -Job $sub.Action -Force -ErrorAction SilentlyContinue
        }
    }
    $leftover = $null
    while ($queue.TryDequeue([ref]$leftover)) {
        Write-Host $leftover
    }
}

exit $exitCode
