#requires -Version 7.0
<# Read-only staging checks plus bounded private-runtime tests. No setup execution or live capture. #>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$StageDir,
    [string]$ReferenceReport
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$buildRoot = Join-Path $projectRoot 'build/installer'
if (-not $ReferenceReport) { $ReferenceReport = Join-Path $projectRoot 'docs/validation/faction_sound_presence_replay_results.json' }
$runId = (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$outputDir = Join-Path $buildRoot "validation/$runId"
$work = Join-Path $outputDir 'isolated runtime'
$utf8 = [Text.UTF8Encoding]::new($false)

function Hash([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Within([string]$Path, [string]$Root) {
    $full = [IO.Path]::GetFullPath($Path)
    $prefix = [IO.Path]::GetFullPath($Root).TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    if (-not $full.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { throw "Path outside intended directory: $full" }
    return $full
}
function File-List([string]$Root) {
    $queue = [Collections.Generic.Stack[string]]::new(); $queue.Push($Root)
    $result = [Collections.Generic.List[object]]::new(); [long]$bytes = 0
    while ($queue.Count) {
        foreach ($item in Get-ChildItem -LiteralPath $queue.Pop() -Force) {
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Reparse point not accepted: $($item.FullName)" }
            if ($item.PSIsContainer) { $queue.Push($item.FullName); continue }
            $bytes += $item.Length
            if ($result.Count -ge 12000 -or $bytes -gt 2GB) { throw 'Bounded inventory exceeded.' }
            $result.Add([pscustomobject]@{ path = [IO.Path]::GetRelativePath($Root, $item.FullName).Replace('\', '/'); fullPath = $item.FullName; bytes = $item.Length })
        }
    }
    return @($result | Sort-Object path)
}
function Inventory([string]$Root) {
    return @(File-List $Root | ForEach-Object { [ordered]@{ path = $_.path; bytes = $_.bytes; sha256 = Hash $_.fullPath } })
}
function Copy-Tree([string]$From, [string]$To) {
    foreach ($item in File-List $From) {
        $dest = Within (Join-Path $To $item.path) $To
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest)) | Out-Null
        [IO.File]::Copy($item.fullPath, $dest, $false)
    }
}
function Run-Python([string[]]$Arguments, [string]$Name, [int]$TimeoutSeconds = 120, [string]$InputText = '', [string]$OfflineTestCapture = '') {
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $python; $info.WorkingDirectory = $work
    $info.UseShellExecute = $false; $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $true; $info.RedirectStandardOutput = $true; $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = $utf8; $info.StandardErrorEncoding = $utf8; $info.StandardInputEncoding = $utf8
    foreach ($nameToRemove in @($info.Environment.Keys)) {
        if ($nameToRemove.StartsWith('PYTHON', [StringComparison]::OrdinalIgnoreCase) -or $nameToRemove -in @('A2_RADAR_PYTHON', 'VIRTUAL_ENV', '__PYVENV_LAUNCHER__')) {
            $info.Environment.Remove($nameToRemove) | Out-Null
        }
    }
    $info.Environment['PATH'] = (Join-Path $env:SystemRoot 'System32') + ';' + $env:SystemRoot
    if ($OfflineTestCapture) { $info.Environment['AION_TEST_PCAP'] = $OfflineTestCapture }
    if ($Name -eq 'service_jsonl') { $info.Environment['A2_POSITION_TEST_OUTPUT'] = Join-Path $outputDir 'position probe.json' }
    foreach ($arg in @('-I', '-B', '-X', 'utf8') + $Arguments) { $info.ArgumentList.Add($arg) }
    $process = [Diagnostics.Process]::new(); $process.StartInfo = $info
    try {
        if (-not $process.Start()) { throw "Unable to start private Python for $Name" }
        $stdout = $process.StandardOutput.ReadToEndAsync(); $stderr = $process.StandardError.ReadToEndAsync()
        if ($InputText) { $process.StandardInput.Write($InputText) }
        $process.StandardInput.Close()
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) { $process.Kill($true); $process.WaitForExit(); throw "$Name timed out." }
        $out = $stdout.GetAwaiter().GetResult(); $err = $stderr.GetAwaiter().GetResult()
        [IO.File]::WriteAllText((Join-Path $outputDir "$Name.stdout.log"), $out, $utf8)
        [IO.File]::WriteAllText((Join-Path $outputDir "$Name.stderr.log"), $err, $utf8)
        return [pscustomobject]@{ exitCode = $process.ExitCode; stdout = $out; stderr = $err }
    } finally { $process.Dispose() }
}
function Require-Success($Result, [string]$Name) {
    if ($Result.exitCode -ne 0) { throw "$Name failed with exit code $($Result.exitCode); see $outputDir" }
}

$StageDir = (Resolve-Path -LiteralPath $StageDir).Path
Within $StageDir (Join-Path $buildRoot 'stage') | Out-Null
Within $outputDir (Join-Path $buildRoot 'validation') | Out-Null
if (Test-Path -LiteralPath $outputDir) { throw 'Validation destination already exists.' }
[IO.Directory]::CreateDirectory($outputDir) | Out-Null
$reportPath = Join-Path $outputDir 'installer_validation.json'
$protected = [ordered]@{}
$stageBefore = Inventory $StageDir
$report = [ordered]@{
    schemaVersion = 1; runId = $runId; passed = $false; stageDir = $StageDir; isolatedCopy = $work
    osInstallationPerformed = $false; liveCaptureStarted = $false; realAudioRequested = $false
    limitations = @('This checks a development Windows machine, not a clean Windows installation.', 'Setup install/upgrade/uninstall and UAC are not executed.', 'Npcap is only enumerated and used to read supplied offline captures.')
}
try {
    $stageManifestPath = Join-Path $StageDir 'installer/stage_manifest.json'
    $stageManifest = Get-Content -LiteralPath $stageManifestPath -Raw | ConvertFrom-Json
    $lockPath = Join-Path $StageDir 'installer/dependencies.lock.json'
    $lock = Get-Content -LiteralPath $lockPath -Raw | ConvertFrom-Json
    if ($stageManifest.schemaVersion -ne 1 -or $lock.schemaVersion -ne 1 -or (Hash $lockPath) -ne $stageManifest.lockSha256) { throw 'Invalid stage/lock manifest.' }
    $seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    foreach ($entry in $stageManifest.files) {
        if (-not $seen.Add($entry.path)) { throw 'Duplicate staged manifest path.' }
        $path = Within (Join-Path $StageDir $entry.path) $StageDir
        if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or (Hash $path) -ne $entry.sha256 -or (Get-Item -LiteralPath $path).Length -ne $entry.bytes) { throw "Staged file mismatch: $($entry.path)" }
    }
    if ($stageBefore.Count -ne ($seen.Count + 1)) { throw 'Unexpected additional or missing files in stage.' }
    $report.stageManifestSha256 = Hash $stageManifestPath
    $report.stagedFilesVerified = $seen.Count
    $reference = Get-Content -LiteralPath $ReferenceReport -Raw | ConvertFrom-Json
    if (-not $reference.passed -or $reference.cases.Count -ne 6) { throw 'Reference must contain six passing captures.' }
    $protected[$ReferenceReport] = Hash $ReferenceReport
    $validatorSource = Join-Path $projectRoot 'tools/validate_capture_replay.py'
    $protected[$validatorSource] = Hash $validatorSource
    $historicalReports = Join-Path $projectRoot 'docs/validation'
    if (Test-Path -LiteralPath $historicalReports -PathType Container) {
        foreach ($file in Get-ChildItem -LiteralPath $historicalReports -File) { $protected[$file.FullName] = Hash $file.FullName }
    }
    foreach ($case in $reference.cases) {
        foreach ($key in @('capture', 'expected_records')) {
            $path = [string]$case.$key
            $hash = Hash $path
            if ($hash -ne $case.input_sha256.$key) { throw "Historical replay input changed: $path" }
            $protected[$path] = $hash
        }
    }
    Copy-Tree $StageDir $work
    $copyBefore = Inventory $work
    if (($stageBefore | ConvertTo-Json -Depth 10 -Compress) -cne ($copyBefore | ConvertTo-Json -Depth 10 -Compress)) { throw 'Isolated copy differs from stage.' }
    $report.isolatedCopyMatchesStage = $true
    $python = Join-Path $work 'runtime/python/python.exe'
    $pthPath = Join-Path $work ('runtime/python/' + $lock.python.pthFile)
    $pth = @(Get-Content -LiteralPath $pthPath | Where-Object { $_.Trim() -and -not $_.Trim().StartsWith('#') })
    if (($pth -join "`n") -cne (@($lock.python.stdlibZip, '.', '../../backend') -join "`n")) { throw 'Unexpected private Python _pth.' }
    if (-not (Test-Path -LiteralPath (Join-Path $work ('runtime/python/' + $lock.python.license)) -PathType Leaf)) { throw 'Python license missing.' }
    $probeCode = @'
import ctypes, json, os, struct, sys, winsound
import radar_service, player_protocol, packet_stream, npcap_capture
data = {'executable': sys.executable, 'version': '.'.join(map(str, sys.version_info[:3])), 'bits': struct.calcsize('P') * 8, 'isolated': sys.flags.isolated, 'site_imported': 'site' in sys.modules, 'sys_path': sys.path, 'python_environment': sorted(k for k in os.environ if k.upper().startswith('PYTHON')), 'path': os.environ.get('PATH'), 'vendor': player_protocol.verify_vendor(), 'modules': {m.__name__: m.__file__ for m in (radar_service, player_protocol, packet_stream, npcap_capture)}}
print(json.dumps(data))
'@
    $probe = Run-Python @('-c', $probeCode) 'runtime_probe' 30
    Require-Success $probe 'Runtime import probe'
    $info = $probe.stdout | ConvertFrom-Json
    if ([IO.Path]::GetFullPath($info.executable) -ine [IO.Path]::GetFullPath($python) -or $info.version -ne $lock.python.version -or $info.bits -ne 64 -or $info.isolated -ne 1 -or $info.site_imported -or $info.python_environment.Count -ne 0) { throw 'Private-runtime identity/isolation mismatch.' }
    foreach ($property in $info.modules.PSObject.Properties) { Within $property.Value (Join-Path $work 'backend') | Out-Null }
    foreach ($path in $info.sys_path) { Within $path $work | Out-Null }
    $report.privateRuntime = $info
    $prereq = Run-Python @((Join-Path $work 'installer/check_prerequisites.py'), '--app-dir', $work) 'prerequisites' 30
    $report.prerequisites = @{ exitCode = $prereq.exitCode; result = ($prereq.stdout | ConvertFrom-Json) }
    Require-Success $prereq 'Read-only prerequisites probe'
    $service = Run-Python @((Join-Path $work 'backend/prototypes/contact_distance_delta_002/shared_service.py')) 'service_jsonl' 30 "{`"command`":`"interfaces`"}`n{`"command`":`"quit`"}`n"
    Require-Success $service 'JSONL service'
    $probeView = Get-Content -LiteralPath (Join-Path $outputDir 'position probe.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($probeView.schemaVersion -ne 1 -or $probeView.running -or $probeView.error) { throw 'Unexpected position state' }
    $report.positionIdleChecked = $true
    $messages = @($service.stdout -split '\r?\n' | Where-Object { $_.Trim() } | ForEach-Object { $_ | ConvertFrom-Json })
    if (-not $messages.Count -or @($messages | Where-Object { $_.schemaVersion -ne 1 }).Count) { throw 'Invalid JSONL response schema.' }
    $interfaces = @($messages | Where-Object { $_.type -eq 'interfaces' })
    $statuses = @($messages | Where-Object { $_.type -eq 'status' })
    if (-not $interfaces.Count -or @($statuses | Where-Object { $_.status -in @('error', 'capturing', 'syncing') }).Count) { throw 'JSONL interfaces/quit did not finish in a non-capturing state.' }
    $report.jsonl = @{ exitCode = $service.exitCode; messages = $messages.Count; interfacesMessages = $interfaces.Count; interfaceCount = @($interfaces[-1].adapters).Count; captureStarted = $false }
    # Add tests and the unmodified validator to this disposable copy only.
    foreach ($testFile in File-List (Join-Path $projectRoot 'backend/tests')) { $protected[$testFile.fullPath] = Hash $testFile.fullPath }
    Copy-Tree (Join-Path $projectRoot 'backend/tests') (Join-Path $work 'backend/tests')
    [IO.Directory]::CreateDirectory((Join-Path $work 'tools')) | Out-Null
    $validator = Join-Path $work 'tools/validate_capture_replay.py'
    [IO.File]::Copy($validatorSource, $validator, $false)
    if ((Hash $validator) -ne $protected[$validatorSource]) { throw 'Copied replay validator differs.' }
    $fixtureCases = @($reference.cases | Where-Object { $_.expected_records -match '(^|[\\/])2026-12-08_event_20_players[\\/]' })
    if ($fixtureCases.Count -ne 1) { throw 'Expected one pinned event20 capture for the offline integration test.' }
    $testCode = @'
import json, pathlib, sys, unittest
root = pathlib.Path(sys.argv[1]).resolve()
# Test files use both `backend.foo` and `foo`; production _pth remains untouched.
sys.path.insert(0, str(root))
suite = unittest.defaultTestLoader.discover(str(root / 'backend' / 'tests'))
result = unittest.TextTestRunner(verbosity=2).run(suite)
passed = result.wasSuccessful() and result.testsRun > 0 and not result.skipped
print(json.dumps({'passed':passed, 'tests':result.testsRun, 'errors':len(result.errors), 'failures':len(result.failures), 'skipped':len(result.skipped)}))
raise SystemExit(0 if passed else 1)
'@
    $tests = Run-Python @('-c', $testCode, $work) 'backend_tests' 180 -OfflineTestCapture ([string]$fixtureCases[0].capture)
    Require-Success $tests 'Backend tests'
    $report.backendTests = @{ exitCode = $tests.exitCode; result = ($tests.stdout | ConvertFrom-Json); log = 'backend_tests.stderr.log'; offlineFixture = $fixtureCases[0].capture; fixtureSha256 = $fixtureCases[0].input_sha256.capture }
    $replayOutput = Join-Path $outputDir 'private_python_presence_replay_results.json'
    $arguments = [Collections.Generic.List[string]]::new(); $arguments.Add($validator)
    foreach ($case in $reference.cases) {
        $arguments.Add('--capture'); $arguments.Add([string]$case.capture)
        $arguments.Add('--expected-records'); $arguments.Add([string]$case.expected_records)
    }
    $arguments.Add('--output'); $arguments.Add($replayOutput)
    $replay = Run-Python $arguments.ToArray() 'six_capture_replay' 600
    Require-Success $replay 'Six-capture replay'
    $comparisonCode = @'
import json, pathlib, sys
reference = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
actual = json.loads(pathlib.Path(sys.argv[2]).read_text(encoding='utf-8-sig'))
errors = []
if not actual['passed'] or len(actual['cases']) != 6: errors.append('six passing cases required')
keys = ('capture','expected_records','input_sha256','inputs_unchanged','packets_read','pipeline_stats','synchronized_flows','transport_resets','flow_mapping','expected','actual','frozen_canonical_identity_checks','reference_errors','protocol_errors','mismatches','passed','eof_policy')
for i, (want, got) in enumerate(zip(reference['cases'], actual['cases'])):
    for key in keys:
        if want[key] != got[key]: errors.append({'case':i,'field':key})
if reference['vendor'] != actual['vendor']: errors.append('vendor differs')
for key, value in actual['code_sha256'].items():
    oldkey = key.removeprefix('backend.')
    if reference['code_sha256'].get(key, reference['code_sha256'].get(oldkey)) != value: errors.append({'code':key})
result = {'passed':not errors,'captures':len(actual['cases']),'records':sum(f['record_count'] for c in actual['cases'] for f in c['actual'].values()),'packets':sum(c['packets_read'] for c in actual['cases']),'identity_checks':sum(c['frozen_canonical_identity_checks'] for c in actual['cases']),'differences':errors}
pathlib.Path(sys.argv[3]).write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
print(json.dumps(result))
raise SystemExit(0 if not errors else 1)
'@
    $comparisonPath = Join-Path $outputDir 'historical_comparison.json'
    $comparison = Run-Python @('-c', $comparisonCode, $ReferenceReport, $replayOutput, $comparisonPath) 'historical_comparison' 60
    Require-Success $comparison 'Comparison with historical six-capture reference'
    $report.replay = $comparison.stdout | ConvertFrom-Json
    $report.replayReport = @{ path = $replayOutput; sha256 = Hash $replayOutput }
    $report.passed = $true
} catch {
    $report.error = $_.Exception.Message
    throw
} finally {
    $stageAfter = Inventory $StageDir
    $report.stageUnchanged = (($stageBefore | ConvertTo-Json -Depth 10 -Compress) -ceq ($stageAfter | ConvertTo-Json -Depth 10 -Compress))
    $changes = @()
    foreach ($path in $protected.Keys) { if (-not (Test-Path -LiteralPath $path) -or (Hash $path) -ne $protected[$path]) { $changes += $path } }
    $report.protectedInputHashes = $protected
    $report.protectedInputsUnchanged = ($changes.Count -eq 0)
    $report.changedInputs = $changes
    if (-not $report.stageUnchanged -or -not $report.protectedInputsUnchanged) { $report.passed = $false }
    [IO.File]::WriteAllText($reportPath, ($report | ConvertTo-Json -Depth 40) + "`n", $utf8)
    Write-Host "Installer validation report: $reportPath"
}
if (-not $report.passed) { throw 'Installer validation failed; see report.' }
