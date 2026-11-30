param(
    [string]$Python = 'python',
    [string]$OutputDirectory = 'dist/onefile',
    [string]$WorkDirectory = 'build/onefile',
    [switch]$Console
)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Windows build must run on Windows.' }
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    $SourcePath = (Get-Location).Path
    $OutputPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
    $WorkPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($WorkDirectory)
    $StagePath = Join-Path $WorkPath 'resources'
    $SpecPath = Join-Path $WorkPath 'spec'
    $CachePath = Join-Path $WorkPath 'cache'
    New-Item -ItemType Directory -Force -Path $StagePath, $SpecPath | Out-Null

    & $Python scripts/bundle_ffmpeg.py $StagePath
    if ($LASTEXITCODE -ne 0) { throw 'Bundling verified FFmpeg failed.' }
    $PythonLicense = & $Python -c "import sys,pathlib; print(pathlib.Path(sys.base_prefix) / 'LICENSE.txt')"
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $PythonLicense)) { throw 'Python license was not found.' }
    Copy-Item -LiteralPath $PythonLicense -Destination (Join-Path $StagePath 'PYTHON-LICENSE.txt')

    $WindowMode = if ($Console) { '--console' } else { '--windowed' }
    $BuildArgs = @(
        '--noconfirm', '--clean', $WindowMode, '--onefile',
        '--name', '360-конвертер', '--version-file', (Join-Path $SourcePath 'scripts/windows_version_info.txt'),
        '--distpath', $OutputPath, '--workpath', $CachePath, '--specpath', $SpecPath,
        '--collect-submodules', 'PIL', '--copy-metadata', 'Pillow', '--copy-metadata', 'numpy',
        '--exclude-module', 'imageio_ffmpeg',
        '--add-binary', ('{0}:bin' -f (Join-Path $StagePath 'bin/ffmpeg.exe')),
        '--add-data', ('{0}:licenses' -f (Join-Path $StagePath 'licenses')),
        '--add-data', ('{0}:.' -f (Join-Path $StagePath 'PYTHON-LICENSE.txt')),
        '--add-data', ('{0}:.' -f (Join-Path $SourcePath 'README.md')),
        '--add-data', ('{0}:.' -f (Join-Path $SourcePath 'THIRD_PARTY.md')),
        '--add-data', ('{0}:.' -f (Join-Path $SourcePath 'requirements-dev.lock.txt')),
        '--add-data', ('{0}:presets' -f (Join-Path $SourcePath 'presets')),
        '--add-data', ('{0}:docs' -f (Join-Path $SourcePath 'docs')),
        (Join-Path $SourcePath 'launch.py')
    )
    & $Python -m PyInstaller @BuildArgs
    if ($LASTEXITCODE -ne 0) { throw 'Single-file PyInstaller build failed.' }
    $Executable = Join-Path $OutputPath '360-конвертер.exe'
    & $Python scripts/check_windows_bundle.py $Executable
    if ($LASTEXITCODE -ne 0) { throw 'Single-file verification failed; do not distribute this build.' }
    Write-Output "Built and verified standalone executable: $Executable"
} finally { Pop-Location }
