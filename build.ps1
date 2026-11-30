# Build VoiceScribe: a PyInstaller folder, then an Inno Setup installer.
#
#   .\build.ps1                       # exe folder + installer (if Inno Setup is installed)
#   .\build.ps1 -SkipInstaller        # exe folder only
#   .\build.ps1 -Edition stratablue   # build the edition in editions\stratablue.json
#
# Output: dist\VoiceScribe\VoiceScribe.exe and dist\VoiceScribe-Setup-<version>.exe
# Needs Python 3.11+ on PATH. Inno Setup 6 (https://jrsoftware.org/isinfo.php) for the installer.

param([switch]$SkipInstaller, [string]$Edition = "default")
# Not "Stop": Windows PowerShell 5.1 treats native tools' stderr logging as an
# error. Each step checks $LASTEXITCODE instead.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

$version = (Select-String -Path ui.py -Pattern 'APP_VERSION = "(.+)"').Matches[0].Groups[1].Value
$editionFile = "editions\$Edition.json"
if (-not (Test-Path $editionFile)) { throw "No edition file $editionFile" }
$ed = Get-Content -Raw $editionFile | ConvertFrom-Json
$appName = $ed.app_name
$publisher = $ed.publisher
Write-Host "Building $appName $version (edition: $Edition, publisher: $publisher)"

if (-not (Test-Path .venv)) { python -m venv .venv }
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --quiet --upgrade pip
& $py -m pip install --quiet -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

New-Item -ItemType Directory -Force build | Out-Null
Copy-Item brand\windows\voicescribe.ico build\voicescribe.ico -Force
# voicescribe.spec bundles this; edition.py reads it at runtime.
Copy-Item $editionFile build\edition.json -Force

$v = $version.Split('.') + @('0', '0', '0')
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($($v[0]), $($v[1]), $($v[2]), 0), prodvers=($($v[0]), $($v[1]), $($v[2]), 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', '$publisher'),
    StringStruct('FileDescription', '$appName'),
    StringStruct('FileVersion', '$version'),
    StringStruct('ProductName', '$appName'),
    StringStruct('ProductVersion', '$version')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
"@ | Set-Content -Encoding utf8 build\version_info.txt

& $py -m PyInstaller voicescribe.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Write-Host "Built dist\VoiceScribe\VoiceScribe.exe"

if ($SkipInstaller) { return }
$iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    Write-Warning "Inno Setup 6 not found; skipped the installer. Install it with: winget install JRSoftware.InnoSetup"
    return
}
& $iscc "/DAppVersion=$version" "/DAppTitle=$appName" "/DAppPublisherName=$publisher" installer\voicescribe.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
Write-Host "Built dist\VoiceScribe-Setup-$version.exe"
