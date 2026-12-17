param(
    [Parameter(Mandatory=$true)][string]$ReportDir,
    [Parameter(Mandatory=$true)][ValidateSet('ble-usb','ble')][string]$Variant,
    [Parameter(Mandatory=$true)][string]$Samples,
    [Parameter(Mandatory=$true)][string]$Plan,
    [string]$PackageA,
    [string]$NcsRoot='D:\ncs\v3.4.0',
    [string]$ToolchainRoot='D:\ncs\toolchains\dcbdc366a1'
)
# Week 13 CH3: the week 10 ble-usb / ble image (radio on, every s, W10-D4) with package A's head weights.
# Same steps as build_week10.ps1 and build_week13.ps1 (both unchanged): authenticate the inputs, write the
# build ID, build one variant (fast kernel), static checks, pkg generate/display. Differences from week 10:
#   - head_parameters.h = package A firmware/head_parameters.h (SHA-256 552bc7eb...), copied into the
#     build's generated directory; application device/week13/ble (week 10 sources through their paths,
#     R3 firmware directory not on the include path);
#   - one more static check, check_week13_build.py (which header the compiler read), and 0 warnings.
# The W8-D3 sample set and the W10-D4 plan are the week 10 ones, so week10_build_check.json
# (check_week10_build.py, unchanged) is written as for a week 10 image.
# No device or serial access; DFU is a separate step (flash_week13.ps1).
$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$AppDir = Join-Path $RepoRoot 'device\week13\ble'
$Week10Dir = Join-Path $RepoRoot 'device\week10'
$HostPython = Join-Path $RepoRoot 'device\host\.venv\Scripts\python.exe'
if (-not $PackageA) { $PackageA = Join-Path $RepoRoot 'ml\data\package-a\m1-v4-package-a-20261105-v1' }
$ReportDir = [IO.Path]::GetFullPath($ReportDir)
$Samples = [IO.Path]::GetFullPath($Samples)
$Plan = [IO.Path]::GetFullPath($Plan)
$PackageA = [IO.Path]::GetFullPath($PackageA)
$BuildDir = Join-Path $ReportDir 'build'
$Zip = Join-Path $ReportDir ('adaptive_split_week13_' + $Variant + '.zip')
if ((Test-Path -LiteralPath $BuildDir) -or (Test-Path -LiteralPath $Zip)) {
    throw 'Use a fresh report/build directory; preserve all prior firmware'
}
foreach ($path in @($NcsRoot,$ToolchainRoot,$HostPython,$AppDir,$Week10Dir,$Samples,$Plan,$PackageA)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Required environment missing: $path" }
}
# Package A (W13-D8): manifest f005b3ea... (Release sv3-m1-v4-package-a-20261112), header 552bc7eb...
# (registry r3 draft, device.head_parameters). The graph header is the week 4/5 one (same architecture;
# both head_parameters.h declare the same arrays, only the values differ).
$PackageManifestSha256 = 'f005b3ea4e2440186bce4218c537b12f3b54fe734631c56a90c2378748aedf2f'
$HeaderSha256 = '552bc7eb3960ce84e17d30ce20f9c82f40468130457828892ae5c0fbeb78833e'
$PackageManifest = Join-Path $PackageA 'manifest.json'
$Header = Join-Path $PackageA 'firmware\head_parameters.h'
$manifestHash = (Get-FileHash -LiteralPath $PackageManifest -Algorithm SHA256).Hash.ToLower()
if ($manifestHash -ne $PackageManifestSha256) { throw "Package A manifest SHA-256 $manifestHash != $PackageManifestSha256" }
$headerHash = (Get-FileHash -LiteralPath $Header -Algorithm SHA256).Hash.ToLower()
if ($headerHash -ne $HeaderSha256) { throw "Package A head_parameters.h SHA-256 $headerHash != $HeaderSha256" }
$listed = (Get-Content -LiteralPath $PackageManifest -Raw -Encoding UTF8 | ConvertFrom-Json).files |
    Where-Object { $_.path -eq 'firmware/head_parameters.h' }
if ($null -eq $listed -or $listed.sha256 -ne $HeaderSha256) { throw 'Package A manifest does not list this head_parameters.h' }
$GraphAnchor = 'b91b5cd664cae32f03e49b91669bb337fbea950c575d2b0a0da8959818d37b6c'
$graph = Join-Path $RepoRoot 'device\generated\week4_graph.h'
if ((Get-FileHash -LiteralPath $graph -Algorithm SHA256).Hash.ToLower() -ne $GraphAnchor) {
    throw 'device/generated/week4_graph.h differs from the week 4/5 anchor'
}
function Assert-Generated([string]$Dir, [string]$What, [string]$Field, [string]$Expected, $FileAnchors) {
    $manifest = Get-Content -LiteralPath (Join-Path $Dir 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($manifest.status -ne 'PASS' -or $manifest.$Field -ne $Expected) {
        throw "$What $Dir is not the PASS set $Expected"
    }
    foreach ($name in $FileAnchors.Keys) {
        $hash = (Get-FileHash -LiteralPath (Join-Path $Dir $name) -Algorithm SHA256).Hash.ToLower()
        if ($hash -ne $FileAnchors[$name] -or $hash -ne $manifest.outputs_sha256.$name) {
            throw "$What file $name SHA-256 $hash differs from its anchor or its manifest"
        }
    }
}
# W8-D3 set and W10-D4 ble plan: the anchors of build_week10.ps1.
$SetSha256 = '7cfecbb213eb7226b30ac0872239806f8435c093451951be7c77d12f3cc31639'
$SampleAnchors = [ordered]@{
    'week8_inputs.h' = '4091e4613e0680aebd7c656c408311534a5645bf4ab30ef3faf0d7e896d41317'
    'samples.csv' = 'd77e8c662d03818f94c345c2c2f6d385c431768da20899b88ac54227857b5e20'
    'reference_s2.npz' = 'e7407378e7870afbfa94b850f809c85165a1d640673d1f01bbd32f6d1aab76d5'
}
$PlanSha256 = '27e20954494cdecdfaf45246cd00a16a5e113ef24e617b57e925a9783c415d33'
$PlanAnchors = [ordered]@{
    'ble_plan.csv' = 'b7b33815c7c2bcb90b5c3dcea89611a3a140e3710289b43098ce08419aa2293b'
    'week10_ble_plan.h' = 'bfe3d7165735f07da748f5a5b9b1e54afce3ffdd54d84560c46c207e807c5749'
}
Assert-Generated $Samples 'Sample set' 'set_sha256' $SetSha256 $SampleAnchors
$planManifest = Get-Content -LiteralPath (Join-Path $Plan 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($planManifest.status -ne 'PASS' -or $planManifest.ble.plan_sha256 -ne $PlanSha256) {
    throw "Plan $Plan is not the PASS week 10 ble plan $PlanSha256"
}
foreach ($name in $PlanAnchors.Keys) {
    $hash = (Get-FileHash -LiteralPath (Join-Path $Plan $name) -Algorithm SHA256).Hash.ToLower()
    if ($hash -ne $PlanAnchors[$name] -or $hash -ne $planManifest.outputs_sha256.$name) {
        throw "Plan file $name SHA-256 $hash differs from its anchor or its manifest"
    }
}
New-Item -ItemType Directory -Path $ReportDir -Force | Out-Null
function Invoke-Logged([string]$Name, [string]$Exe, [string[]]$Arguments) {
    $started = [DateTimeOffset]::UtcNow.ToString('o')
    $ErrorActionPreference = 'Continue'
    $output = & $Exe @Arguments 2>&1
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    $output | Set-Content -LiteralPath (Join-Path $ReportDir ($Name + '.log')) -Encoding UTF8
    $output | Write-Output
    [ordered]@{ executable=$Exe; arguments=$Arguments; cwd=(Get-Location).Path; started_utc=$started;
        finished_utc=[DateTimeOffset]::UtcNow.ToString('o'); exit_code=$code } |
        ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $ReportDir ($Name + '.command.json')) -Encoding UTF8
    if ($code -ne 0) { throw "Week 13 build failed: $Name exit=$code" }
}
$gitExe = (Get-Command git -ErrorAction Stop).Source
$commit = (& $gitExe -C $RepoRoot rev-parse HEAD).Trim()
$porcelain = @(& $gitExe -C $RepoRoot status --porcelain --untracked-files=all)
$dirty = if ($porcelain.Count -gt 0) { '-dirty' } else { '' }
$stamp = [DateTimeOffset]::UtcNow.ToString('yyyyMMddTHHmmssZ')
$buildId = $commit.Substring(0, 12) + $dirty + '-week13-' + $Variant + '-hdrA' + $HeaderSha256.Substring(0, 8) + '-' + $stamp
[ordered]@{ app='week13'; build_id=$buildId; commit=$commit; dirty=($dirty -ne ''); status_porcelain=$porcelain;
    variant=$Variant; kernel='fast'; package_a=$PackageA; package_manifest_sha256=$PackageManifestSha256;
    head_parameters_sha256=$HeaderSha256; graph_sha256=$GraphAnchor; samples_dir=$Samples; set_sha256=$SetSha256;
    sample_anchors=$SampleAnchors; plan_dir=$Plan; plan_sha256=$PlanSha256; plan_anchors=$PlanAnchors } |
    ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $ReportDir 'source.json') -Encoding UTF8
$GeneratedDir = Join-Path $ReportDir 'generated'
New-Item -ItemType Directory -Path $GeneratedDir | Out-Null
# Same macro names as week 10 (week10/main.c prints WEEK10_BUILD_ID in its READY banner).
$buildHeader = "/* GENERATED by device/scripts/build_week13_ble.ps1 - do not edit. */`n#ifndef WEEK10_BUILD_H`n" +
    "#define WEEK10_BUILD_H`n#define WEEK10_BUILD_ID `"$buildId`"`n#define WEEK10_VARIANT `"$Variant`"`n#endif`n"
[IO.File]::WriteAllText((Join-Path $GeneratedDir 'week10_build.h'), $buildHeader, (New-Object Text.UTF8Encoding($false)))
function Copy-Anchored([string]$Source, [string]$Expected) {
    $target = Join-Path $GeneratedDir (Split-Path -Leaf $Source)
    [IO.File]::Copy($Source, $target, $false)
    $copied = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLower()
    if ($copied -ne $Expected) { throw "$target copy SHA-256 $copied != $Expected" }
}
Copy-Anchored (Join-Path $Samples 'week8_inputs.h') $SampleAnchors['week8_inputs.h']
Copy-Anchored (Join-Path $Plan 'week10_ble_plan.h') $PlanAnchors['week10_ble_plan.h']
Copy-Anchored $Header $HeaderSha256

$env:Path = (@($ToolchainRoot,(Join-Path $ToolchainRoot 'mingw64\bin'),(Join-Path $ToolchainRoot 'bin'),
    (Join-Path $ToolchainRoot 'opt\bin'),(Join-Path $ToolchainRoot 'opt\bin\Scripts'),
    (Join-Path $ToolchainRoot 'nrfutil\bin'),(Join-Path $ToolchainRoot 'opt\zephyr-sdk\gnu\arm-zephyr-eabi\bin')) -join ';') + ';' + $env:Path
$env:PYTHONPATH = (Join-Path $ToolchainRoot 'opt\bin') + ';' + (Join-Path $ToolchainRoot 'opt\bin\Lib') + ';' + (Join-Path $ToolchainRoot 'opt\bin\Lib\site-packages')
$env:ZEPHYR_BASE = Join-Path $NcsRoot 'zephyr'
$env:ZEPHYR_TOOLCHAIN_VARIANT = 'zephyr/gnu'
$env:ZEPHYR_SDK_INSTALL_DIR = Join-Path $ToolchainRoot 'opt\zephyr-sdk'
$westExe = (Get-Command west -ErrorAction Stop).Source
# Week 7's radio set and week 10's variant overlay, by absolute path (APPLICATION_CONFIG_DIR is device/week13/ble).
$overlay = ((Join-Path $RepoRoot 'device\week7\overlay-radio.conf') + ';' +
    (Join-Path $Week10Dir "overlay-$Variant.conf")) -replace '\\','/'
$cmakeArgs = @(('-DWEEK13_GENERATED_DIR=' + ($GeneratedDir -replace '\\','/')), "-DEXTRA_CONF_FILE=$overlay",
    '-DCMAKE_EXPORT_COMPILE_COMMANDS=ON')
Push-Location $NcsRoot
try {
    Invoke-Logged 'build' $westExe (@('build','--no-sysbuild','-b','nrf52840dongle/nrf52840','-d',$BuildDir,
        $AppDir,'--') + $cmakeArgs)
} finally { Pop-Location }
Remove-Item Env:PYTHONHOME,Env:PYTHONPATH -ErrorAction SilentlyContinue
# 0 warnings (TC4a): the compiler output of the build log must hold no "warning:".
$warnings = @(Select-String -LiteralPath (Join-Path $ReportDir 'build.log') -Pattern 'warning:' -SimpleMatch)
if ($warnings.Count -gt 0) { throw "Build log has $($warnings.Count) compiler warning(s); see build.log" }
Invoke-Logged 'check' $HostPython @('-B',(Join-Path $PSScriptRoot 'check_week10_build.py'),'--build',$BuildDir,
    '--variant',$Variant,'--build-id',$buildId,'--set-sha256',$SetSha256,'--plan-sha256',$PlanSha256,
    '--output',(Join-Path $ReportDir 'week10_build_check.json'))
Invoke-Logged 'check13' $HostPython @('-B',(Join-Path $PSScriptRoot 'check_week13_build.py'),'--build',$BuildDir,
    '--report-dir',$ReportDir,'--base-check','week10_build_check.json','--header-sha256',$HeaderSha256,'--output',(Join-Path $ReportDir 'week13_build_check.json'))
$nrfutilExe = Join-Path $ToolchainRoot 'nrfutil\bin\nrfutil.exe'
$savedNrfutilHome = $env:NRFUTIL_HOME
Remove-Item Env:NRFUTIL_HOME -ErrorAction SilentlyContinue
try {
    Invoke-Logged 'pkg-generate' $nrfutilExe @('nrf5sdk-tools','pkg','generate','--hw-version','52','--sd-req=0x00',
        '--application',(Join-Path $BuildDir 'zephyr\zephyr.hex'),'--application-version','13',$Zip)
    Invoke-Logged 'pkg-display' $nrfutilExe @('nrf5sdk-tools','pkg','display',$Zip)
} finally {
    if ($null -ne $savedNrfutilHome) { $env:NRFUTIL_HOME = $savedNrfutilHome }
}
Write-Output "BUILD AND STATIC CHECK COMPLETE (week13 $Variant, package A header): $ReportDir; build_id=$buildId; MCU=PENDING"
