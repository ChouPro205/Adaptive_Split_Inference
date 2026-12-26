param(
    [Parameter(Mandatory=$true)][string]$ReportDir,
    [Parameter(Mandatory=$true)][ValidateSet('bench','c1','c2','c3')][string]$Session,
    [Parameter(Mandatory=$true)][ValidateSet('usb','auto')][string]$Mode,
    [Parameter(Mandatory=$true)][ValidateSet('FLASH','RAM')][string]$Int8Params,
    [string]$PackageA,
    [string]$NcsRoot='D:\ncs\v3.4.0',
    [string]$ToolchainRoot='D:\ncs\toolchains\dcbdc366a1'
)
# Week 16, CH8: lab C image (device/week16/labc), one per session of experiments/labc. Steps as in build_week16_int8.ps1:
# authenticate the inputs, write the build ID, build, no compiler warning, static checks (check_week16_labc_build.py), DFU
# package. Mode auto = PPK2 image that runs the plan by itself; usb = console image for the dry run. Int8Params = where the
# s10 INT8 convolutions read their parameters: one choice for every energy session, made before 04/01/2027.
# No device or serial access; DFU is a separate step (flash_week16.ps1).
$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$AppDir = Join-Path $RepoRoot 'device\week16\labc'
$Package = Join-Path $RepoRoot 'ml\results\s10-int8-v1'
$HostPython = Join-Path $RepoRoot 'device\host\.venv\Scripts\python.exe'
$CmsisNn = Join-Path $NcsRoot 'modules\lib\cmsis-nn'
$CmsisCommit = 'd20117c9e88cf9018d6fa06744dddac700c3e3a1'
$Variant = 'labc-' + $Session + '-' + $Mode
$Plans = Join-Path $RepoRoot 'experiments\labc'
# Package A as in build_week13_ble.ps1 (registry r3: device.head_parameters); the graph header is the week 4/5 anchor.
if (-not $PackageA) { $PackageA = Join-Path $RepoRoot 'ml\data\package-a\m1-v4-package-a-20261105-v1' }
$PackageAManifestSha256 = 'f005b3ea4e2440186bce4218c537b12f3b54fe734631c56a90c2378748aedf2f'
$HeadParametersSha256 = '552bc7eb3960ce84e17d30ce20f9c82f40468130457828892ae5c0fbeb78833e'
$GraphSha256 = 'b91b5cd664cae32f03e49b91669bb337fbea950c575d2b0a0da8959818d37b6c'
$ReportDir = [IO.Path]::GetFullPath($ReportDir)
$BuildDir = Join-Path $ReportDir 'build'
$Zip = Join-Path $ReportDir ('adaptive_split_week16_' + $Variant + '.zip')
if (Test-Path -LiteralPath $ReportDir) { throw 'Use a fresh report directory; preserve all prior firmware' }
foreach ($path in @($NcsRoot,$ToolchainRoot,$HostPython,$AppDir,$Package,$CmsisNn,$PackageA,$Plans)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Required input missing: $path" }
}
$gitExe = (Get-Command git -ErrorAction Stop).Source
if ((& $gitExe -C $CmsisNn rev-parse HEAD).Trim() -ne $CmsisCommit) { throw "CMSIS-NN is not at $CmsisCommit" }
if (@(& $gitExe -C $CmsisNn status --porcelain).Count -gt 0) { throw 'CMSIS-NN has local changes' }
New-Item -ItemType Directory -Path $ReportDir | Out-Null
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
    if ($code -ne 0) { throw "Week 16 build failed: $Name exit=$code" }
}
function Get-Sha256([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLower() }

# Inputs: the plan script checks experiments/labc against its own output before it writes a header.
$GeneratedDir = Join-Path $ReportDir 'generated'
New-Item -ItemType Directory -Path $GeneratedDir | Out-Null
$planScript = Join-Path $PSScriptRoot 'week16_labc_plan.py'
Invoke-Logged 'plan' $HostPython @('-B',$planScript,'header','--plans',$Plans,'--session',$Session,'--output',
    (Join-Path $GeneratedDir 'week16_labc_plan.h'))
Invoke-Logged 'inputs' $HostPython @('-B',$planScript,'inputs','--plans',$Plans,'--output',(Join-Path $GeneratedDir 'week16_labc_inputs.h'))
$plan = Get-Content -LiteralPath (Join-Path $Plans 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$planSha = $plan.sessions.$Session.plan_sha256
$beatsSha = $plan.files_sha256.'beats.csv'
function Copy-Anchored([string]$Source, [string]$Expected) {
    $target = Join-Path $GeneratedDir (Split-Path -Leaf $Source)
    [IO.File]::Copy($Source, $target, $false)
    if ((Get-Sha256 $target) -ne $Expected) { throw "$Source is not $Expected" }
}
if ((Get-Sha256 (Join-Path $PackageA 'manifest.json')) -ne $PackageAManifestSha256) { throw 'Not the manifest of package A' }
if ((Get-Sha256 (Join-Path $RepoRoot 'device\generated\week4_graph.h')) -ne $GraphSha256) { throw 'week4_graph.h differs from its anchor' }
Copy-Anchored (Join-Path $PackageA 'firmware\head_parameters.h') $HeadParametersSha256
# SV3's INT8 package: manifest hash fixed in week16_int8.py, which the check step compares again.
$manifest = Get-Content -LiteralPath (Join-Path $Package 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$manifestSha = Get-Sha256 (Join-Path $Package 'manifest.json')
$paramsSha = $manifest.files.'head_int8_parameters.h'
Copy-Anchored (Join-Path $Package 'head_int8_parameters.h') $paramsSha

$commit = (& $gitExe -C $RepoRoot rev-parse HEAD).Trim()
$porcelain = @(& $gitExe -C $RepoRoot status --porcelain --untracked-files=all)
$dirty = if ($porcelain.Count -gt 0) { '-dirty' } else { '' }
$stamp = [DateTimeOffset]::UtcNow.ToString('yyyyMMddTHHmmssZ')
$buildId = $commit.Substring(0, 12) + $dirty + '-week16-' + $Variant + '-plan' + $planSha.Substring(0, 8) + '-' + $Int8Params.ToLower() + '-' + $stamp
[ordered]@{ app='week16'; build_id=$buildId; commit=$commit; dirty=($dirty -ne ''); status_porcelain=$porcelain;
    variant=$Variant; package=$Package; package_manifest_sha256=$manifestSha; params_header_sha256=$paramsSha;
    session=$Session; mode=$Mode; int8_params=$Int8Params; plan_sha256=$planSha; beats_sha256=$beatsSha;
    package_a_manifest_sha256=$PackageAManifestSha256; head_parameters_sha256=$HeadParametersSha256; cmsis_nn_commit=$CmsisCommit } |
    ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $ReportDir 'source.json') -Encoding UTF8
$buildHeader = @('/* GENERATED by device/scripts/build_week16_labc.ps1 - do not edit. */', '#ifndef WEEK16_BUILD_H',
    '#define WEEK16_BUILD_H', "#define WEEK16_BUILD_ID `"$buildId`"", "#define WEEK16_VARIANT `"$Variant`"",
    '#endif', '') -join "`n"
[IO.File]::WriteAllText((Join-Path $GeneratedDir 'week16_build.h'), $buildHeader, (New-Object Text.UTF8Encoding($false)))

$env:Path = (@($ToolchainRoot,(Join-Path $ToolchainRoot 'mingw64\bin'),(Join-Path $ToolchainRoot 'bin'),
    (Join-Path $ToolchainRoot 'opt\bin'),(Join-Path $ToolchainRoot 'opt\bin\Scripts'),
    (Join-Path $ToolchainRoot 'nrfutil\bin'),(Join-Path $ToolchainRoot 'opt\zephyr-sdk\gnu\arm-zephyr-eabi\bin')) -join ';') + ';' + $env:Path
$env:PYTHONPATH = (Join-Path $ToolchainRoot 'opt\bin') + ';' + (Join-Path $ToolchainRoot 'opt\bin\Lib') + ';' + (Join-Path $ToolchainRoot 'opt\bin\Lib\site-packages')
$env:ZEPHYR_BASE = Join-Path $NcsRoot 'zephyr'
$env:ZEPHYR_TOOLCHAIN_VARIANT = 'zephyr/gnu'
$env:ZEPHYR_SDK_INSTALL_DIR = Join-Path $ToolchainRoot 'opt\zephyr-sdk'
$westExe = (Get-Command west -ErrorAction Stop).Source
# week 7's radio set and week 11's additions for every session with a radio (as the H5 image); SMP only in c3.
$conf = @((Join-Path $AppDir ($Mode + '.conf')))
if ($Session -ne 'bench') { $conf = @((Join-Path $RepoRoot 'device\week7\overlay-radio.conf'),(Join-Path $RepoRoot 'device\week11\overlay-link-radio.conf')) + $conf }
if ($Session -eq 'c3') { $conf += (Join-Path $AppDir 'secure.conf') }
$ramFlag = if ($Int8Params -eq 'RAM') { 'y' } else { 'n' }
Push-Location $NcsRoot
try {
    Invoke-Logged 'build' $westExe @('build','--no-sysbuild','-b','nrf52840dongle/nrf52840','-d',$BuildDir,$AppDir,'--',
        ('-DWEEK16_GENERATED_DIR=' + ($GeneratedDir -replace '\\','/')),('-DEXTRA_CONF_FILE=' + (($conf -join ';') -replace '\\','/')),
        "-DCONFIG_LABC_INT8_PARAMS_RAM=$ramFlag",'-DCMAKE_EXPORT_COMPILE_COMMANDS=ON')
} finally { Pop-Location }
Remove-Item Env:PYTHONHOME,Env:PYTHONPATH -ErrorAction SilentlyContinue
$warnings = @(Select-String -LiteralPath (Join-Path $ReportDir 'build.log') -Pattern 'warning:' -SimpleMatch)
if ($warnings.Count -gt 0) { throw "Build log has $($warnings.Count) compiler warning(s); see build.log" }
Invoke-Logged 'check' $HostPython @('-B',(Join-Path $PSScriptRoot 'check_week16_labc_build.py'),'--report-dir',$ReportDir)
$nrfutilExe = Join-Path $ToolchainRoot 'nrfutil\bin\nrfutil.exe'
$savedNrfutilHome = $env:NRFUTIL_HOME
Remove-Item Env:NRFUTIL_HOME -ErrorAction SilentlyContinue
try {
    Invoke-Logged 'pkg-generate' $nrfutilExe @('nrf5sdk-tools','pkg','generate','--hw-version','52','--sd-req=0x00',
        '--application',(Join-Path $BuildDir 'zephyr\zephyr.hex'),'--application-version','16',$Zip)
    Invoke-Logged 'pkg-display' $nrfutilExe @('nrf5sdk-tools','pkg','display',$Zip)
} finally {
    if ($null -ne $savedNrfutilHome) { $env:NRFUTIL_HOME = $savedNrfutilHome }
}
Write-Output "BUILD AND STATIC CHECK COMPLETE (week16 $Variant): $ReportDir; build_id=$buildId; MCU=PENDING"
