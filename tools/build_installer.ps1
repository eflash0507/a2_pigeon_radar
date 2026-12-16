#requires -Version 7.0
<# Builds in an isolated source copy. No existing Release or OS prerequisite is changed. #>
[CmdletBinding()]
param(
    [string]$ReleaseDir,
    [string]$FlutterPath = 'C:\Tools\src\flutter\bin\flutter.bat',
    [Parameter(Mandatory)][string]$ISCCPath,
    [string]$LockPath,
    [switch]$DownloadMissing,
    [switch]$SkipCompile
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$buildRoot = Join-Path $projectRoot 'build/installer'
if (-not $LockPath) { $LockPath = Join-Path $projectRoot 'installer/dependencies.lock.json' }
$runId = (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$sourceDir = Join-Path $buildRoot "source/$runId"
$stageDir = Join-Path $buildRoot "stage/$runId"
$outputDir = Join-Path $buildRoot "output/$runId"
$logDir = Join-Path $buildRoot "logs/$runId"
$cacheDir = Join-Path $buildRoot 'downloads'
$manifestPath = Join-Path $buildRoot "manifests/build_$runId.json"
$utf8 = [Text.UTF8Encoding]::new($false)

function Hash([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Within([string]$Path, [string]$Root) {
    $full = [IO.Path]::GetFullPath($Path)
    $base = [IO.Path]::GetFullPath($Root).TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    if (-not $full.StartsWith($base, [StringComparison]::OrdinalIgnoreCase)) { throw "Path outside intended directory: $full" }
    return $full
}
function Safe-Leaf([string]$Name) {
    if ([IO.Path]::GetFileName($Name) -ne $Name -or $Name -in @('', '.', '..') -or $Name.Contains(':')) { throw 'Invalid dependency filename.' }
    return $Name
}
function Files([string]$Root, [string[]]$Excluded = @()) {
    if (-not (Test-Path -LiteralPath $Root -PathType Container)) { return @() }
    $todo = [Collections.Generic.Stack[string]]::new()
    $todo.Push([IO.Path]::GetFullPath($Root))
    $result = [Collections.Generic.List[object]]::new()
    [long]$bytes = 0
    while ($todo.Count) {
        foreach ($item in Get-ChildItem -LiteralPath $todo.Pop() -Force) {
            $rel = [IO.Path]::GetRelativePath($Root, $item.FullName).Replace('\', '/')
            $skip = $false
            foreach ($prefix in $Excluded) { if ($rel -eq $prefix -or $rel.StartsWith($prefix + '/')) { $skip = $true; break } }
            if ($skip) { continue }
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Reparse point not accepted: $($item.FullName)" }
            if ($item.PSIsContainer) { $todo.Push($item.FullName); continue }
            $bytes += $item.Length
            if ($result.Count -ge 12000 -or $bytes -gt 2GB) { throw 'Bounded file inventory exceeded.' }
            $result.Add([pscustomobject]@{ path = $rel; fullPath = $item.FullName; bytes = $item.Length })
        }
    }
    return @($result | Sort-Object path)
}
function Inventory([string]$Root) {
    return @(Files $Root | ForEach-Object { [ordered]@{ path = $_.path; bytes = $_.bytes; sha256 = Hash $_.fullPath } })
}
function Copy-Tree([string]$From, [string]$To, [string[]]$Excluded = @()) {
    foreach ($item in Files $From $Excluded) {
        $dest = Within (Join-Path $To $item.path) $To
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest)) | Out-Null
        [IO.File]::Copy($item.fullPath, $dest, $false)
    }
}
function Assert-Signature([string]$Path, [string]$Signer) {
    $sig = Get-AuthenticodeSignature -LiteralPath $Path
    if ($sig.Status -ne 'Valid' -or -not $sig.SignerCertificate -or -not $sig.SignerCertificate.Subject.Contains($Signer, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Unexpected or invalid Authenticode signature: $Path"
    }
    return [ordered]@{ status = [string]$sig.Status; subject = $sig.SignerCertificate.Subject; thumbprint = $sig.SignerCertificate.Thumbprint }
}
function Dependency($Spec, [switch]$Signed) {
    $path = Within (Join-Path $cacheDir (Safe-Leaf $Spec.fileName)) $cacheDir
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        if (-not $DownloadMissing) { throw "Pinned dependency missing from cache: $path. Acquire it or explicitly use -DownloadMissing." }
        if (([uri]$Spec.url).Scheme -ne 'https') { throw 'Only HTTPS dependency URLs are accepted.' }
        $partial = $path + '.' + $runId + '.partial'
        Invoke-WebRequest -Uri $Spec.url -OutFile $partial -MaximumRedirection 5 -TimeoutSec 180
        if ((Hash $partial) -ne $Spec.sha256) { throw "Downloaded hash differs from lock: $($Spec.fileName); lock was not changed." }
        if ($Signed) { Assert-Signature $partial $Spec.expectedSigner | Out-Null }
        [IO.File]::Move($partial, $path, $false)
    }
    if ((Hash $path) -ne $Spec.sha256) { throw "Cached dependency hash differs from lock: $path" }
    if ($Signed) { Assert-Signature $path $Spec.expectedSigner | Out-Null }
    return $path
}
function Run([string]$Exe, [string[]]$Arguments, [string]$Cwd, [int]$TimeoutSeconds, [string]$Name) {
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $Exe; $info.WorkingDirectory = $Cwd
    $info.UseShellExecute = $false; $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true; $info.RedirectStandardError = $true
    foreach ($arg in $Arguments) { $info.ArgumentList.Add($arg) }
    $process = [Diagnostics.Process]::new(); $process.StartInfo = $info
    try {
        if (-not $process.Start()) { throw "Unable to start $Name" }
        $stdout = $process.StandardOutput.ReadToEndAsync(); $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) { $process.Kill($true); $process.WaitForExit(); throw "$Name timed out." }
        $out = $stdout.GetAwaiter().GetResult(); $err = $stderr.GetAwaiter().GetResult()
        [IO.File]::WriteAllText((Join-Path $logDir "$Name.stdout.log"), $out, $utf8)
        [IO.File]::WriteAllText((Join-Path $logDir "$Name.stderr.log"), $err, $utf8)
        if ($process.ExitCode -ne 0) { throw "$Name failed with exit code $($process.ExitCode); see $logDir" }
    } finally { $process.Dispose() }
}
function Flutter([string[]]$Arguments, [string]$Name) {
    # A child PowerShell invokes the .bat without concatenating shell-unescaped paths.
    $literal = "'" + $FlutterPath.Replace("'", "''") + "'"
    $parts = @($Arguments | ForEach-Object { "'" + $_.Replace("'", "''") + "'" })
    $code = "`$ErrorActionPreference = 'Stop'; & $literal " + ($parts -join ' ') + '; exit $LASTEXITCODE'
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($code))
    Run (Get-Command pwsh -ErrorAction Stop).Source @('-NoLogo', '-NoProfile', '-NonInteractive', '-EncodedCommand', $encoded) $sourceDir 900 $Name
}

$oldRelease = Join-Path $projectRoot 'build/windows/x64/runner/Release'
$oldInventory = Inventory $oldRelease
$report = [ordered]@{ schemaVersion = 1; runId = $runId; passed = $false; stageDir = $stageDir; outputDir = $outputDir; existingRelease = $oldRelease; osInstallationPerformed = $false }
try {
    foreach ($path in @($sourceDir, $stageDir, $outputDir, $logDir)) {
        Within $path $buildRoot | Out-Null
        if (Test-Path -LiteralPath $path) { throw "Run destination already exists: $path" }
        [IO.Directory]::CreateDirectory($path) | Out-Null
    }
    [IO.Directory]::CreateDirectory($cacheDir) | Out-Null
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($manifestPath)) | Out-Null
    $lock = Get-Content -LiteralPath $LockPath -Raw | ConvertFrom-Json
    if ($lock.schemaVersion -ne 1 -or $lock.python.archiveRoot -ne '') { throw 'Unsupported dependency lock layout.' }
    foreach ($spec in @($lock.python, $lock.vc, $lock.inno)) { if ($spec.sha256 -notmatch '^[a-fA-F0-9]{64}$') { throw 'Missing pinned SHA-256.' } }
    $pythonZip = Dependency $lock.python
    $tcltk = Dependency $lock.position.tcltk -Signed
    $vcInstaller = Dependency $lock.vc -Signed
    $innoInstaller = Dependency $lock.inno -Signed
    $ISCCPath = (Resolve-Path -LiteralPath $ISCCPath).Path
    if ((Hash $ISCCPath) -ne $lock.inno.compilerSha256) { throw 'ISCC hash differs from the verified compiler lock.' }
    $compilerSignature = Assert-Signature $ISCCPath $lock.inno.expectedSigner
    $versionText = Get-Content -LiteralPath (Join-Path $projectRoot 'pubspec.yaml') -Raw
    if ($versionText -notmatch '(?m)^version:\s*(\d+\.\d+\.\d+)(?:\+\d+)?\s*$') { throw 'Cannot read application version.' }
    $appVersion = $Matches[1]
    $report.lockSha256 = Hash $LockPath
    $report.appVersion = $appVersion
    $report.dependencies = [ordered]@{
        python = @{ path = $pythonZip; sha256 = Hash $pythonZip }
        position = @{ tcltk = Hash $tcltk; wheels = $lock.position.wheels }
        vc = @{ path = $vcInstaller; sha256 = Hash $vcInstaller; signature = Assert-Signature $vcInstaller $lock.vc.expectedSigner }
        inno = @{ path = $innoInstaller; sha256 = Hash $innoInstaller; signature = Assert-Signature $innoInstaller $lock.inno.expectedSigner }
        compiler = @{ path = $ISCCPath; sha256 = Hash $ISCCPath; fileVersion = (Get-Item -LiteralPath $ISCCPath).VersionInfo.FileVersion; signature = $compilerSignature }
    }
    if (-not $ReleaseDir) {
        foreach ($dir in @('lib', 'assets', 'windows', 'backend')) {
            $excluded = if ($dir -eq 'windows') { @('flutter/ephemeral') } else { @('__pycache__') }
            Copy-Tree (Join-Path $projectRoot $dir) (Join-Path $sourceDir $dir) $excluded
        }
        foreach ($name in @('pubspec.yaml', 'pubspec.lock', 'analysis_options.yaml', 'l10n.yaml', '.metadata')) {
            $inputFile = Join-Path $projectRoot $name
            if (Test-Path -LiteralPath $inputFile -PathType Leaf) { [IO.File]::Copy($inputFile, (Join-Path $sourceDir $name), $false) }
        }
        $report.sourceSnapshot = Inventory $sourceDir
        Write-Host "Building isolated source: $sourceDir"
        Flutter @('pub', 'get', '--offline', '--enforce-lockfile') 'flutter_pub_get'
        Flutter @('build', 'windows', '--release', '--no-pub', '--dart-define=A2_BUNDLED_POSITION=true') 'flutter_build'
        $ReleaseDir = Join-Path $sourceDir 'build/windows/x64/runner/Release'
    }
    $ReleaseDir = (Resolve-Path -LiteralPath $ReleaseDir).Path
    foreach ($name in @('a2_pigeon_radar.exe', 'flutter_windows.dll', 'data/app.so', 'backend/radar_service.py',
            'backend/prototypes/contact_distance_delta_002/shared_service.py',
            'backend/prototypes/contact_distance_delta_002/installed_window.py',
            'backend/prototypes/visual_position/tracking.py')) {
        if (-not (Test-Path -LiteralPath (Join-Path $ReleaseDir $name) -PathType Leaf)) { throw "Incomplete Release: $name" }
    }
    if (Test-Path -LiteralPath (Join-Path $ReleaseDir 'a2_ef_radar.exe')) { throw 'Release still contains the obsolete executable.' }
    if (Test-Path -LiteralPath (Join-Path $ReleaseDir 'runtime')) { throw 'Release must not already contain a runtime; prevent mixed runtime versions.' }
    $report.releaseSource = $ReleaseDir
    $report.releaseFiles = Inventory $ReleaseDir
    Copy-Tree $ReleaseDir $stageDir
    $runtime = Join-Path $stageDir 'runtime/python'
    [IO.Directory]::CreateDirectory($runtime) | Out-Null
    $archive = [IO.Compression.ZipFile]::OpenRead($pythonZip)
    try {
        if ($archive.Entries.Count -gt 1000) { throw 'Unexpected Python archive entry count.' }
        [long]$expandedBytes = 0
        foreach ($entry in $archive.Entries) {
            $expandedBytes += $entry.Length
            if ($expandedBytes -gt 256MB -or $entry.Length -gt 128MB) { throw 'Python archive size bound exceeded.' }
            if ($entry.FullName.Contains(':') -or (($entry.ExternalAttributes -shr 16) -band 0xF000) -eq 0xA000) { throw 'Unsafe Python ZIP entry.' }
            $destination = Within (Join-Path $runtime $entry.FullName) $runtime
            if ($entry.FullName.EndsWith('/')) { [IO.Directory]::CreateDirectory($destination) | Out-Null; continue }
            [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($destination)) | Out-Null
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $destination, $false)
        }
    } finally { $archive.Dispose() }
    foreach ($name in @($lock.python.pthFile, $lock.python.stdlibZip, $lock.python.license, 'python.exe')) {
        Safe-Leaf $name | Out-Null
        if (-not (Test-Path -LiteralPath (Join-Path $runtime $name) -PathType Leaf)) { throw "Missing Python runtime file: $name" }
    }
    $report.pythonExecutableSignature = Assert-Signature (Join-Path $runtime 'python.exe') $lock.python.expectedSigner
    $pth = "$($lock.python.stdlibZip)`n.`n../../backend`n"
    [IO.File]::WriteAllText((Join-Path $runtime $lock.python.pthFile), $pth, $utf8)
    Run (Join-Path $runtime 'python.exe') @('-I','-B','-X','utf8',
        (Join-Path $projectRoot 'tools/stage_position.py'), $cacheDir, $runtime, $LockPath
    ) $stageDir 180 'stage_position'
    $installerDir = Join-Path $stageDir 'installer'
    [IO.Directory]::CreateDirectory($installerDir) | Out-Null
    [IO.File]::Copy((Join-Path $projectRoot 'installer/check_prerequisites.py'), (Join-Path $installerDir 'check_prerequisites.py'), $false)
    [IO.File]::Copy((Join-Path $projectRoot 'windows/runner/resources/app_icon.ico'), (Join-Path $installerDir 'app_icon.ico'), $false)
    [IO.File]::Copy($LockPath, (Join-Path $installerDir 'dependencies.lock.json'), $false)
    $probePosition = "import sys; sys.path.insert(0,sys.argv[1]); from check_prerequisites import check_runtime; from pathlib import Path; check_runtime(Path(sys.argv[2]))"
    Run (Join-Path $runtime 'python.exe') @('-I','-B','-X','utf8','-c',$probePosition,$installerDir,$stageDir) $stageDir 40 'position_imports'
    $stageManifest = [ordered]@{
        schemaVersion = 1; runId = $runId; appVersion = $appVersion; lockSha256 = Hash $LockPath
        pythonVersion = $lock.python.version; pthFile = $lock.python.pthFile; pthLines = @($lock.python.stdlibZip, '.', '../../backend')
        files = Inventory $stageDir
    }
    [IO.File]::WriteAllText((Join-Path $installerDir 'stage_manifest.json'), ($stageManifest | ConvertTo-Json -Depth 20) + "`n", $utf8)
    $report.stageManifestSha256 = Hash (Join-Path $installerDir 'stage_manifest.json')
    if (-not $SkipCompile) {
        Run $ISCCPath @(
            "/DStageDir=$stageDir", "/DOutputDir=$outputDir", "/DAppVersion=$appVersion",
            "/DVcRedistPath=$vcInstaller", "/DVcMinVersion=$($lock.vc.minVersion)",
            (Join-Path $projectRoot 'installer/a2_pigeon_radar.iss')
        ) $projectRoot 600 'iscc'
        $setup = Join-Path $outputDir "A2_pigeon_radar_Setup_${appVersion}_x64.exe"
        if (-not (Test-Path -LiteralPath $setup -PathType Leaf)) { throw 'Expected setup was not produced.' }
        $report.setup = @{ path = $setup; sha256 = Hash $setup; bytes = (Get-Item -LiteralPath $setup).Length; signatureStatus = [string](Get-AuthenticodeSignature -LiteralPath $setup).Status }
    }
    $report.compiled = -not $SkipCompile
    $report.passed = $true
} catch {
    $report.error = $_.Exception.Message
    throw
} finally {
    $newInventory = Inventory $oldRelease
    $report.existingReleaseUnchanged = (($oldInventory | ConvertTo-Json -Depth 8 -Compress) -ceq ($newInventory | ConvertTo-Json -Depth 8 -Compress))
    if (-not $report.existingReleaseUnchanged) { $report.passed = $false }
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($manifestPath)) | Out-Null
    [IO.File]::WriteAllText($manifestPath, ($report | ConvertTo-Json -Depth 30) + "`n", $utf8)
    Write-Host "Build manifest: $manifestPath"
    Write-Host "Stage: $stageDir"
}
if (-not $report.passed -or -not $report.existingReleaseUnchanged) { throw 'Installer build validation failed; see build manifest.' }
