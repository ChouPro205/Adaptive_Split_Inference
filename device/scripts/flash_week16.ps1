param(
    [Parameter(Mandatory=$true)][ValidatePattern('^(?i:COM)[0-9]+$')][string]$Port,
    [Parameter(Mandatory=$true)][string]$ReportDir,
    [Parameter(Mandatory=$true)][string]$ReceiptDir,
    [string]$ToolchainRoot='D:\ncs\toolchains\dcbdc366a1',
    [switch]$AllowDirty
)
# DEVICE STEP: USB DFU of a week 16 build whose static check PASSED (build_week16_int8.ps1). Same steps and
# receipt as flash_week13.ps1. $Port must be the bootloader port (nRF52 SDFU USB, VID_1915&PID_521F), found
# right before use (press RESET on the long edge; the red LED pulses). A dirty-tree image is refused unless
# -AllowDirty. The image ends before the NVS partition, so the nonce store of weeks 6-13 is kept.
$ErrorActionPreference = 'Stop'
$ReportDir = [IO.Path]::GetFullPath($ReportDir)
$check = Get-Content -LiteralPath (Join-Path $ReportDir 'week16_build_check.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$source = Get-Content -LiteralPath (Join-Path $ReportDir 'source.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($check.status -ne 'PASS') { throw 'Static build check is not PASS; no DFU attempted' }
if ($source.app -ne 'week16' -or $source.build_id -ne $check.build_id) { throw 'Not a checked week 16 build output' }
if ($source.dirty -and -not $AllowDirty) { throw "Image $($source.build_id) was built from a dirty tree" }
$Port = $Port.ToUpper()
$boot = @(Get-CimInstance Win32_PnPEntity | Where-Object { $_.PNPDeviceID -like 'USB\VID_1915&PID_521F*' -and $_.Name -like "*($Port)*" })
if ($boot.Count -ne 1) { throw "$Port is not the nRF52 bootloader port; press RESET (long edge) and look again" }
$variant = $check.variant
$zip = Join-Path $ReportDir ('adaptive_split_week16_' + $variant + '.zip')
$nrfutilExe = Join-Path $ToolchainRoot 'nrfutil\bin\nrfutil.exe'
foreach ($path in @($zip,$nrfutilExe)) { if (-not (Test-Path -LiteralPath $path)) { throw "Missing: $path" } }
$stamp = [DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(7)).ToString('yyyyMMdd-HHmmss')
New-Item -ItemType Directory -Path $ReceiptDir -Force | Out-Null
$name = "dfu-$stamp-week16-" + $variant
$receiptPath = Join-Path $ReceiptDir ($name + '.json')
$logPath = Join-Path $ReceiptDir ($name + '.log')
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
    [ordered]@{ origin='REAL_USB_DFU'; port=$Port; app='week16'; variant=$variant; build_id=$check.build_id;
        dirty=$source.dirty; report_dir=$ReportDir; zip=$zip;
        zip_sha256=(Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLower();
        bin_sha256=$check.bin_sha256; elf_sha256=$check.elf_sha256;
        package_manifest_sha256=$source.package_manifest_sha256; params_header_sha256=$source.params_header_sha256;
        executable=$nrfutilExe; arguments=$arguments; exit_code=$code;
        timestamp=[DateTimeOffset]::UtcNow.ToString('o') } |
        ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $receiptPath -Encoding UTF8
} finally { if ($null -ne $savedNrfutilHome) { $env:NRFUTIL_HOME = $savedNrfutilHome } }
if ($code -ne 0) { throw "USB DFU failed: exit=$code; log=$logPath" }
Write-Output "DFU completed (week16 $variant, $($check.build_id)); receipt=$receiptPath."
