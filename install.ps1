# install.ps1 - Pickleball Analysis 1.1.1 for Windows 10 / 11 x64 (SPEC v2.24-v2.26).
# Run it from the folder you downloaded (git clone or the zip):  powershell -ExecutionPolicy Bypass -File install.ps1
# Run it again from a newer copy to update: the library of matches stays, the program is replaced (config\default.yaml
# too). Close the app and let running analyses finish first: the script refuses while anything runs from its .venv.
# It installs into -Dir (default %LOCALAPPDATA%\PickleballAnalysis): Python 3.10 in .venv, torch (CUDA 12.4 when
# nvidia-smi answers, else CPU), the packages of requirements.lock (and requirements-tensorrt.lock with the GPU's
# torch), this program (not editable), the models of
# models/MANIFEST.json (checked by SHA-256), ffmpeg when missing, the desktop shortcut "Pickleball Analysis", then
# runs "pba doctor". Only cmdlets and the WScript.Shell object: it also runs in Constrained Language mode.
# Saved as UTF-8 with BOM so that Windows PowerShell 5.1 reads the Vietnamese messages.
param(
    [string]$Dir = (Join-Path $env:LOCALAPPDATA 'PickleballAnalysis'),
    [switch]$Cpu,          # torch for the CPU even when an NVIDIA card answers
    [switch]$NoShortcut,   # no desktop shortcut
    [switch]$Yes           # yes to every question (Astral's uv installer when winget is missing)
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Windows PowerShell downloads are many times slower with a progress bar
$Src = $PSScriptRoot
$Torch = '2.6.0'; $Vision = '0.21.0'       # the newest torch with both CUDA 12.4 and CPU wheels (Question 91)
$Start = Get-Date

function Say([string]$m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Fail([string]$m) { Write-Host "LỖI: $m" -ForegroundColor Red; exit 1 }
function Ask([string]$q) {
    if ($Yes) { return $true }
    return ((Read-Host "$q [c/K]") -match '^(c|có|co|y|yes)$')
}
function Update-PathFromRegistry {
    $machine = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment').Path
    $user = (Get-ItemProperty 'HKCU:\Environment' -ErrorAction SilentlyContinue).Path
    $env:Path = "$machine;$user;$env:LOCALAPPDATA\Microsoft\WinGet\Links;$env:USERPROFILE\.local\bin"
}
function Test-Exe([string]$exe) { return [bool](Get-Command $exe -ErrorAction SilentlyContinue) }
function Install-Winget([string]$id) {
    if (-not (Test-Exe 'winget')) { return $false }
    & winget install --id $id -e --silent --accept-source-agreements --accept-package-agreements | Out-Host
    Update-PathFromRegistry
    return $true
}
function Get-Sha([string]$path) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $null }
    return (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower()
}
function Invoke-Uv { & uv @args; if ($LASTEXITCODE -ne 0) { Fail "uv $($args -join ' ') (mã $LASTEXITCODE)" } }

# ---- 0. what is installed from where, and nothing running from it ----------------------------------------------------
if ('AMD64' -notin $env:PROCESSOR_ARCHITECTURE, $env:PROCESSOR_ARCHITEW6432) { Fail 'cần Windows 64-bit (x64).' }
foreach ($f in 'pyproject.toml', 'requirements.lock', 'requirements-tensorrt.lock', 'models\MANIFEST.json', 'config\default.yaml') {
    if (-not (Test-Path (Join-Path $Src $f))) { Fail "thiếu $f cạnh install.ps1: hãy chạy từ thư mục mã nguồn." }
}
$Dir = (New-Item -ItemType Directory -Force -Path $Dir).FullName   # absolute: the checks, the shortcut and Push-Location need it
$Venv = Join-Path $Dir '.venv'
$Py = Join-Path $Venv 'Scripts\python.exe'
$busy = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$Venv\*" })
if ($busy.Count) {
    Fail "ứng dụng hoặc một trận đang phân tích vẫn chạy ($($busy.Count) tiến trình từ $Venv): đóng cửa sổ Pickleball Analysis, chờ trận chạy xong rồi chạy lại."
}
Say "Cài Pickleball Analysis vào $Dir (mã nguồn: $Src)"

# ---- 1. uv -----------------------------------------------------------------------------------------------------------
Update-PathFromRegistry
if (-not (Test-Exe 'uv')) {
    Say 'Cài uv (trình quản lý Python) bằng winget'
    if (-not (Install-Winget 'astral-sh.uv') -or -not (Test-Exe 'uv')) {
        if (-not (Ask 'Không cài được uv bằng winget. Tải uv từ trang chính thức của Astral (astral.sh)?')) { Fail 'cần uv để cài.' }
        & powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex'
        Update-PathFromRegistry
        if (-not (Test-Exe 'uv')) { Fail 'chưa cài được uv: xem https://docs.astral.sh/uv/' }
    }
}
Say "uv: $(& uv --version)"

# ---- 2. the files a run reads next to .venv (config, schemas, models) and the guides ----------------------------------
$same = ((Resolve-Path $Src).Path.TrimEnd('\') -eq (Resolve-Path $Dir).Path.TrimEnd('\'))
if (-not $same) {
    foreach ($d in 'config', 'schemas', 'models', 'docs') { New-Item -ItemType Directory -Force -Path (Join-Path $Dir $d) | Out-Null }
    Copy-Item -Path (Join-Path $Src 'config\*') -Destination (Join-Path $Dir 'config') -Recurse -Force
    Copy-Item -Path (Join-Path $Src 'schemas\*') -Destination (Join-Path $Dir 'schemas') -Recurse -Force
    Copy-Item -LiteralPath (Join-Path $Src 'models\MANIFEST.json') -Destination (Join-Path $Dir 'models') -Force
    foreach ($f in 'docs\USER_GUIDE_VI.md', 'docs\CAMERA_SETUP.md') { Copy-Item -LiteralPath (Join-Path $Src $f) -Destination (Join-Path $Dir 'docs') -Force }
    foreach ($f in 'README.md', 'CHANGELOG.md') { Copy-Item -LiteralPath (Join-Path $Src $f) -Destination $Dir -Force }
}

# ---- 3. Python 3.10 and torch ------------------------------------------------------------------------------------------
if (-not (Test-Path $Py)) {
    Say 'Tạo môi trường Python 3.10'
    Invoke-Uv venv --python 3.10 $Venv
}
$gpu = $false
if (-not $Cpu -and (Test-Exe 'nvidia-smi')) {
    & nvidia-smi -L | Out-Host
    $gpu = ($LASTEXITCODE -eq 0)
}
$flavour = if ($gpu) { 'cu124' } else { 'cpu' }
Say "Cài torch $Torch ($flavour)"
Invoke-Uv pip install --python $Py --no-deps --index-url "https://download.pytorch.org/whl/$flavour" "torch==$Torch+$flavour" "torchvision==$Vision+$flavour"

# ---- 4. the pinned packages and this program -----------------------------------------------------------------------------
Say 'Cài các gói (requirements.lock)'
Invoke-Uv pip install --python $Py -r (Join-Path $Src 'requirements.lock')
if ($gpu) {   # the detectors' TensorRT engines (SPEC v2.28); built once on this machine at the first analysis
    Say 'Cài TensorRT (requirements-tensorrt.lock)'
    Invoke-Uv pip install --python $Py -r (Join-Path $Src 'requirements-tensorrt.lock')
}
Say 'Cài chương trình'
Invoke-Uv pip install --python $Py --no-deps --reinstall-package pickleball-analysis $Src

# ---- 5. the models, checked by SHA-256 -----------------------------------------------------------------------------------
$manifest = Get-Content -Raw -LiteralPath (Join-Path $Src 'models\MANIFEST.json') | ConvertFrom-Json
foreach ($p in $manifest.PSObject.Properties) {   # the program's own models come with the source; a bad copy goes
    $dst = Join-Path $Dir ($p.Name -replace '/', '\')
    $local = Join-Path $Src ($p.Name -replace '/', '\')
    if ((Get-Sha $dst) -eq $p.Value.ToLower()) { continue }
    if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
    if ((Get-Sha $local) -eq $p.Value.ToLower()) {
        New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
        Copy-Item -LiteralPath $local -Destination $dst -Force
    }
}
Say 'Tải các mô hình còn thiếu (nếu có)'
$fetch = 'from pickleball_analysis.config import load_config; from pickleball_analysis.detect.models import ensure_pretrained as get; ' +
    'c = load_config(); p = c.persons; get(str(p.weights), str(p.cache_dir), str(p.download_url), p.sha256); ' +
    'get(str(c.pose.weights), str(p.cache_dir), str(p.download_url), c.pose.sha256)'   # the run's own download: config's URL, SHA-256, safety scan
Push-Location $Dir
& $Py -c $fetch
Pop-Location
foreach ($p in $manifest.PSObject.Properties) {
    if ((Get-Sha (Join-Path $Dir ($p.Name -replace '/', '\'))) -ne $p.Value.ToLower()) {
        Fail "mô hình $($p.Name) thiếu hoặc không đúng SHA-256 của MANIFEST: kiểm tra mạng (hoặc tải lại mã nguồn đầy đủ) rồi chạy lại."
    }
}
Say 'Mô hình: đủ và đúng'

# ---- 6. ffmpeg -----------------------------------------------------------------------------------------------------------
if (-not (Test-Exe 'ffmpeg')) {
    Say 'Cài ffmpeg bằng winget'
    if (-not (Install-Winget 'Gyan.FFmpeg') -or -not (Test-Exe 'ffmpeg')) {
        Write-Host 'Chưa cài được ffmpeg: cài tay từ https://www.gyan.dev/ffmpeg/builds/ rồi chạy lại.' -ForegroundColor Yellow
    }
}

# ---- 7. the desktop shortcut ---------------------------------------------------------------------------------------------
$Pba = Join-Path $Venv 'Scripts\pba.exe'
if (-not $NoShortcut) {
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut((Join-Path $shell.SpecialFolders.Item('Desktop') 'Pickleball Analysis.lnk'))
    $lnk.TargetPath = $Pba
    $lnk.Arguments = 'app'
    $lnk.WorkingDirectory = $Dir
    $lnk.WindowStyle = 7   # minimised: the window only shows the app's address; closing it stops the app
    $lnk.Description = 'Pickleball Analysis - phân tích trận đấu'
    $lnk.Save()
    Say 'Lối tắt "Pickleball Analysis" đã ở màn hình Desktop'
}

# ---- 8. the machine check ------------------------------------------------------------------------------------------------
& $Pba --version
& $Pba doctor
$rc = $LASTEXITCODE
$min = '{0:N1}' -f ((Get-Date) - $Start).TotalMinutes
if ($rc -ne 0) {
    Write-Host "Đã cài sau $min phút, nhưng máy còn LỖI (các dòng LỖI ở trên): sửa chúng rồi chạy lại install.ps1 trước khi phân tích." -ForegroundColor Red
} else {
    Say "Xong sau $min phút. Mở lối tắt 'Pickleball Analysis' trên Desktop để bắt đầu."
}
exit $rc
