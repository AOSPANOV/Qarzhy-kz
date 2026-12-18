param(
    [switch]$NoBrowser,
    [switch]$NoPause,
    [string]$PythonPath
)

$ErrorActionPreference = 'Stop'
$port = 8765
$url = "http://127.0.0.1:$port/"
Set-Location -LiteralPath $PSScriptRoot

function Test-QarzhyServer {
    try {
        $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2
        return $response.StatusCode -eq 200 -and $response.Content -match '<title>\s*Qarzhy KZ'
    }
    catch {
        return $false
    }
}

function Test-PortInUse {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $pending = $client.ConnectAsync('127.0.0.1', $port)
        return $pending.Wait(500) -and $client.Connected
    }
    catch {
        return $false
    }
    finally {
        $client.Close()
    }
}

function Open-Qarzhy {
    if (-not $NoBrowser) {
        Start-Process -FilePath $url
    }
}

function Wait-ForUser {
    if (-not $NoPause) {
        Read-Host 'Press Enter to close'
    }
}

function Get-PythonCandidate {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$Prefix = @()
    )

    if (-not (Test-Path -LiteralPath $FilePath -PathType Leaf)) {
        return $null
    }
    try {
        $versionText = & $FilePath @Prefix --version 2>$null
    }
    catch {
        return $null
    }
    if ($LASTEXITCODE -ne 0 -or "$versionText" -notmatch 'Python\s+(\d+)\.(\d+)') {
        return $null
    }
    $version = [version]::new([int]$Matches[1], [int]$Matches[2])
    if ($version -lt [version]'3.10') {
        return $null
    }
    return @{
        FilePath = $FilePath
        Prefix = $Prefix
    }
}

function Start-Qarzhy {
    if (Test-QarzhyServer) {
        Write-Host "Qarzhy KZ is already running at $url"
        Open-Qarzhy
        return 0
    }
    if (Test-PortInUse) {
        Write-Host "Port $port is already used by another application; Qarzhy was not started." -ForegroundColor Yellow
        Wait-ForUser
        return 1
    }

    $python = $null
    if ($PythonPath) {
        $python = Get-PythonCandidate -FilePath $PythonPath
    }
    else {
        $pyLauncher = Get-Command 'py.exe' -ErrorAction SilentlyContinue
        if ($pyLauncher) {
            $python = Get-PythonCandidate -FilePath $pyLauncher.Source -Prefix @('-3')
        }
        if (-not $python) {
            $pythonCommand = Get-Command 'python.exe' -ErrorAction SilentlyContinue
            if ($pythonCommand) {
                $python = Get-PythonCandidate -FilePath $pythonCommand.Source
            }
        }
    }
    if (-not $python) {
        Write-Host 'Python 3.10 or later was not found. Install Python and enable the Python launcher or add python.exe to PATH.' -ForegroundColor Red
        Wait-ForUser
        return 1
    }

    $arguments = @()
    $arguments += $python.Prefix
    $arguments += @('run.py', '--host', '127.0.0.1', '--port', "$port")
    try {
        $serverProcess = Start-Process `
            -FilePath $python.FilePath `
            -ArgumentList $arguments `
            -WorkingDirectory $PSScriptRoot `
            -PassThru
    }
    catch {
        Write-Host "Could not start Python: $($_.Exception.Message)" -ForegroundColor Red
        Wait-ForUser
        return 1
    }

    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if (Test-QarzhyServer) {
            Write-Host "Qarzhy KZ is ready at $url"
            Open-Qarzhy
            return 0
        }
        if ($serverProcess.HasExited) {
            break
        }
        Start-Sleep -Milliseconds 500
    }

    Write-Host 'Qarzhy did not become ready. Check the Python server window for the error.' -ForegroundColor Red
    Wait-ForUser
    return 1
}

$mutex = [System.Threading.Mutex]::new($false, 'Local\QarzhyKZLauncher')
$ownsMutex = $false
$exitCode = 0
try {
    try {
        $ownsMutex = $mutex.WaitOne(0)
    }
    catch [System.Threading.AbandonedMutexException] {
        $ownsMutex = $true
    }

    if (-not $ownsMutex) {
        if (Test-QarzhyServer) {
            Open-Qarzhy
        }
        else {
            Write-Host 'Another Qarzhy launch is already in progress. Please wait.'
        }
        return
    }

    $exitCode = Start-Qarzhy
}
finally {
    if ($ownsMutex) {
        $mutex.ReleaseMutex()
    }
    $mutex.Dispose()
}

if ($exitCode -ne 0) {
    exit $exitCode
}
