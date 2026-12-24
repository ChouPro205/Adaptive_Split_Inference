param(
    [Parameter(Mandatory=$true)][string]$ReportDir,
    [Parameter(Mandatory=$true)][ValidateSet('ble-usb','ble')][string]$Variant,
    [Parameter(Mandatory=$true)][string]$Inputs,
    [string]$PackageA,
    [string]$NcsRoot='D:\ncs\v3.4.0',
    [string]$ToolchainRoot='D:\ncs\toolchains\dcbdc366a1'
)
# Week 13 G2 r3 (W13-D3): the week 13 ble-usb / ble image (device/week13/ble, package A's head, no source changed)
# with the 100 DS2 beats of W13-D4 and the 100-round plan, both from generate_week13_g2_inputs.py (-Inputs).
# Same steps and static checks as build_week13_ble.ps1, which stays anchored to the W8-D3 set and the 50-round
# plan of W10-D4. Only the sample set, the plan and their anchors differ.
# The image holds DS2 beats: keep -ReportDir outside the repository.
# No device or serial access; DFU is a separate step (flash_week13.ps1).
$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$AppDir = Join-Path $RepoRoot 'device\week13\ble'
$Week10Dir = Join-Path $RepoRoot 'device\week10'
$HostPython = Join-Path $RepoRoot 'device\host\.venv\Scripts\python.exe'
if (-not $PackageA) { $PackageA = Join-Path $RepoRoot 'ml\data\package-a\m1-v4-package-a-20261105-v1' }
$ReportDir = [IO.Path]::GetFullPath($ReportDir)
$Inputs = [IO.Path]::GetFullPath($Inputs)
$PackageA = [IO.Path]::GetFullPath($PackageA)
$BuildDir = Join-Path $ReportDir 'build'
$Zip = Join-Path $ReportDir ('adaptive_split_week13_' + $Variant + '.zip')
if ($ReportDir.StartsWith($RepoRoot + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'The image holds DS2 beats: use a report directory outside the repository'
}
if ((Test-Path -LiteralPath $BuildDir) -or (Test-Path -LiteralPath $Zip)) {
    throw 'Use a fresh report/build directory; preserve all prior firmware'
}
foreach ($path in @($NcsRoot,$ToolchainRoot,$HostPython,$AppDir,$Week10Dir,$Inputs,$PackageA)) {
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
# Anchors of the PASS output of generate_week13_g2_inputs.py of 20/12/2026 (deterministic: a regenerated
# directory gives the same files).
$SetSha256 = 'cfd0730291f74207818d4adaa4b0d9e54056a04b140fe5b2bed88de9b88a843f'
$PlanSha256 = '56d7e78ad5cac42819e49420d708c29cd94be7711678776a655db9f11cc9dd5e'
$InputAnchors = [ordered]@{
    'week8_inputs.h' = '1110241763c8e4f48e939053e5774b0bc1781d4fd24b99842f9dda3f5b401f6b'
    'week10_ble_plan.h' = '69c7ae52d0e879cb91dd7ae50652a68920c079432124b680929121e2de70dcaa'
    'ble_plan.csv' = 'cf9f7e786f58d16f214810882252eb0978ab82b29170ac9975d7f9eb0f00d242'
    'set.csv' = '30129186830fc890a6d17dea8f51e07b35dc81523e0391bbdd38afc2e5ffb13e'
    'refs.csv' = '16674ba84fa9c1cc82eb7fe2292c07a204bbfba71a1072051966a85a14367eec'
    's10.csv' = 'eb7cf35235f53471fbf925c8d7e3433cb3e98ff4ed9fc9e23b61d442eae4be17'
}
$inputManifest = Get-Content -LiteralPath (Join-Path $Inputs 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($inputManifest.status -ne 'PASS' -or $inputManifest.set_sha256 -ne $SetSha256 -or $inputManifest.plan_sha256 -ne $PlanSha256) {
    throw "$Inputs is not the PASS G2 set $SetSha256 with plan $PlanSha256"
}
foreach ($name in $InputAnchors.Keys) {
    $hash = (Get-FileHash -LiteralPath (Join-Path $Inputs $name) -Algorithm SHA256).Hash.ToLower()
    if ($hash -ne $InputAnchors[$name] -or $hash -ne $inputManifest.outputs_sha256.$name) {
        throw "G2 input file $name SHA-256 $hash differs from its anchor or its manifest"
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
$buildId = $commit.Substring(0, 12) + $dirty + '-week13-g2-' + $Variant + '-hdrA' + $HeaderSha256.Substring(0, 8) + '-' + $stamp
[ordered]@{ app='week13'; build_id=$buildId; commit=$commit; dirty=($dirty -ne ''); status_porcelain=$porcelain;
    variant=$Variant; kernel='fast'; package_a=$PackageA; package_manifest_sha256=$PackageManifestSha256;
    head_parameters_sha256=$HeaderSha256; graph_sha256=$GraphAnchor; inputs_dir=$Inputs; set_sha256=$SetSha256;
    plan_sha256=$PlanSha256; input_anchors=$InputAnchors } |
    ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $ReportDir 'source.json') -Encoding UTF8
$GeneratedDir = Join-Path $ReportDir 'generated'
New-Item -ItemType Directory -Path $GeneratedDir | Out-Null
# Same macro names as week 10 (week10/main.c prints WEEK10_BUILD_ID in its READY banner).
$buildHeader = "/* GENERATED by device/scripts/build_week13_g2.ps1 - do not edit. */`n#ifndef WEEK10_BUILD_H`n" +
    "#define WEEK10_BUILD_H`n#define WEEK10_BUILD_ID `"$buildId`"`n#define WEEK10_VARIANT `"$Variant`"`n#endif`n"
[IO.File]::WriteAllText((Join-Path $GeneratedDir 'week10_build.h'), $buildHeader, (New-Object Text.UTF8Encoding($false)))
function Copy-Anchored([string]$Source, [string]$Expected) {
    $target = Join-Path $GeneratedDir (Split-Path -Leaf $Source)
    [IO.File]::Copy($Source, $target, $false)
    $copied = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLower()
    if ($copied -ne $Expected) { throw "$target copy SHA-256 $copied != $Expected" }
}
Copy-Anchored (Join-Path $Inputs 'week8_inputs.h') $InputAnchors['week8_inputs.h']
Copy-Anchored (Join-Path $Inputs 'week10_ble_plan.h') $InputAnchors['week10_ble_plan.h']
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
Write-Output "BUILD AND STATIC CHECK COMPLETE (week13 G2 $Variant, package A header): $ReportDir; build_id=$buildId; MCU=PENDING"
