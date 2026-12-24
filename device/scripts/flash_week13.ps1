param(
    [Parameter(Mandatory=$true)][ValidatePattern('^(?i:COM)[0-9]+$')][string]$Port,
    [Parameter(Mandatory=$true)][string]$ReportDir,
    [Parameter(Mandatory=$true)][string]$ReceiptDir,
    [string]$ToolchainRoot='D:\ncs\toolchains\dcbdc366a1',
    [switch]$AllowDirty
)
# DEVICE STEP: USB DFU of a build_week13.ps1 (dev, dev-usb) or build_week13_ble.ps1 (ble, ble-usb) output
# whose two static checks PASSED (week 9 or week 10 checks + package A header). Same steps and receipt fields as flash_week9.ps1 (hash-locked), plus the header
# SHA-256 in the receipt. $Port must be the bootloader port (nRF52 SDFU USB, VID_1915&PID_521F), found
# right before use (press RESET on the long edge; the red LED pulses). A dirty-tree image is refused
# unless -AllowDirty (bench/debug only, never the image of a PPK2 session). The images end before the
# NVS partition (check_week9_build.py), so the nonce store of weeks 6-12 is kept.
$ErrorActionPreference = 'Stop'
$ReportDir = [IO.Path]::GetFullPath($ReportDir)
$baseChecks = @('week9_build_check.json','week10_build_check.json' | Where-Object { Test-Path -LiteralPath (Join-Path $ReportDir $_) })
if ($baseChecks.Count -ne 1) { throw "Expected one base check file in $ReportDir, found $($baseChecks.Count)" }
$check = Get-Content -LiteralPath (Join-Path $ReportDir $baseChecks[0]) -Raw -Encoding UTF8 | ConvertFrom-Json
$check13 = Get-Content -LiteralPath (Join-Path $ReportDir 'week13_build_check.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($check.status -ne 'PASS' -or $check13.status -ne 'PASS') { throw 'Static build checks are not both PASS; no DFU attempted' }
if ($check13.build_id -ne $check.build_id) { throw 'week13_build_check.json belongs to another build' }
$source = Get-Content -LiteralPath (Join-Path $ReportDir 'source.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($source.app -ne 'week13') { throw 'Not a week 13 build output' }
if ($source.dirty -and -not $AllowDirty) { throw "Image $($source.build_id) was built from a dirty tree" }
$variant = $check.variant
$zip = Join-Path $ReportDir ('adaptive_split_week13_' + $variant + '.zip')
if (-not (Test-Path -LiteralPath $zip)) { throw "DFU package missing: $zip" }
$nrfutilExe = Join-Path $ToolchainRoot 'nrfutil\bin\nrfutil.exe'
if (-not (Test-Path -LiteralPath $nrfutilExe)) { throw 'nrfutil unavailable' }
$stamp = [DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(7)).ToString('yyyyMMdd-HHmmss')
New-Item -ItemType Directory -Path $ReceiptDir -Force | Out-Null
$name = "dfu-$stamp-week13-" + $variant
$receiptPath = Join-Path $ReceiptDir ($name + '.json')
$logPath = Join-Path $ReceiptDir ($name + '.log')
if ((Test-Path -LiteralPath $receiptPath) -or (Test-Path -LiteralPath $logPath)) { throw 'DFU receipt exists' }
$savedNrfutilHome = $env:NRFUTIL_HOME
Remove-Item Env:NRFUTIL_HOME -ErrorAction SilentlyContinue
try {
    $ErrorActionPreference = 'Continue'
    $arguments = @('nrf5sdk-tools','dfu','usb-serial','--package',$zip,'--port',$Port)
    $output = & $nrfutilExe @arguments 2>&1
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    $output | Set-Content -LiteralPath $logPath -Encoding UTF8
    $output | Write-Output
    [ordered]@{ origin='REAL_USB_DFU'; port=$Port; app='week13'; variant=$variant; kernel=$check.kernel;
        build_id=$check.build_id; dirty=$source.dirty; report_dir=$ReportDir;
        zip=$zip; zip_sha256=(Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLower();
        bin_sha256=$check.bin_sha256; elf_sha256=$check.elf_sha256; set_sha256=$check.set_sha256;
        plan_sha256=$check.plan_sha256; head_parameters_sha256=$source.head_parameters_sha256;
        executable=$nrfutilExe; arguments=$arguments; exit_code=$code;
        timestamp=[DateTimeOffset]::UtcNow.ToString('o') } |
        ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $receiptPath -Encoding UTF8
} finally { if ($null -ne $savedNrfutilHome) { $env:NRFUTIL_HOME = $savedNrfutilHome } }
if ($code -ne 0) { throw "USB DFU failed: exit=$code; log=$logPath" }
Write-Output "DFU completed (week13 $variant, $($check.build_id)); receipt=$receiptPath."
