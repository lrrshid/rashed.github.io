# Builds or refreshes the offline VM kit (cpc-kit\, git-ignored): one folder with everything the air-gapped Linux VM
# needs - the app, its Python packages (wheels), the Python and nginx Docker images, the install scripts, nginx and LDAP
# templates, the guides - carried over by USB and installed with its install.sh (README.txt inside). This PC needs
# internet (PyPI, Docker Hub) but no Docker and no Git: images are fetched with scripts\fetch_image.py. From the
# repository root:
#   powershell -ExecutionPolicy Bypass -File scripts\update_kit.ps1                  (refresh the code; reuse the rest)
#   powershell -ExecutionPolicy Bypass -File scripts\update_kit.ps1 -RebuildWheels   (after changing requirements.txt)
#   powershell -ExecutionPolicy Bypass -File scripts\update_kit.ps1 -FetchImages     (download both images again)
#   powershell -ExecutionPolicy Bypass -File scripts\update_kit.ps1 -Platform linux/arm64   (an ARM VM: wheels+images)
# What it does:
#   1. The kit's own files from predeployment\kit\ (install.sh, app.sh, README.txt, the templates, the Dockerfile),
#      deployment\nginx\nginx.conf as nginx\nginx-docker.conf, and the guides from docs\.
#   2. app\requirements-linux.txt from backend\requirements.txt (Windows-only markers and the -c line removed) and
#      constraints.txt; the wheels for the VM (downloaded if missing or -RebuildWheels), then proves with pip that the
#      VM's offline install will find every package (pip install --dry-run --no-index for the VM's platform).
#   3. backend\ (without tests and dev files), frontend\ and db\ mirrored into app\ (files gone from the repository go
#      from the kit).
#   4. The Docker images python:3.12.10-slim-bookworm and nginx:1.27.3-alpine (fetched if missing), checked to be for
#      the VM's CPU.
#   5. Linux line endings for every text file; VERSION.txt, platform.txt and SHA256SUMS (install.sh checks it).
# Nothing secret goes in: *.env files, keys, certificates and data are never copied, and any found in the kit are
# reported. The alternative with Docker Desktop on the PC (one .tar.gz, installed into /opt/cpc): predeployment\build.ps1.
param(
    [string]$Kit = "cpc-kit",
    [ValidateSet("linux/amd64", "linux/arm64")]
    [string]$Platform = "linux/amd64",
    [switch]$RebuildWheels,
    [switch]$FetchImages
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$baseImage = "python:3.12.10-slim-bookworm"   # the same as predeployment\Dockerfile
$nginxImage = "nginx:1.27.3-alpine"           # the same as predeployment\build.ps1 and deployment\install.sh

function Step($text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }
function Fail($text) { Write-Host ""; Write-Host "ERROR: $text" -ForegroundColor Red; exit 1 }
function Write-Lf($path, $text) { [IO.File]::WriteAllText($path, $text.Replace("`r`n", "`n"), (New-Object Text.UTF8Encoding $false)) }

# The project's .venv (scripts\run_dev.ps1 makes it), else the Python 3.12 installed for this user. Only pip and the
# standard library are used, never the project's packages.
$python = @("$root\.venv\Scripts\python.exe", "$root\..\.venv\Scripts\python.exe",
            "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe") | Where-Object { Test-Path $_ } |
    Select-Object -First 1
if (-not $python) { Fail "No Python 3.12 found: install it, or run scripts\run_dev.ps1 once (it makes .venv)." }
& $python -m pip --version | Out-Null
if ($LASTEXITCODE -ne 0) { Fail "$python has no pip." }
$template = Join-Path $root "predeployment\kit"
$kitDir = Join-Path $root $Kit
$app = Join-Path $kitDir "app"

# A kit made for the other CPU needs other wheels and images: switch both on.
$platformFile = Join-Path $kitDir "platform.txt"
if ((Test-Path $platformFile) -and ((Get-Content $platformFile -Raw).Trim() -ne $Platform)) {
    Write-Host "The kit was for $((Get-Content $platformFile -Raw).Trim()); making it for $Platform (new wheels and images)." -ForegroundColor Yellow
    $RebuildWheels = $true; $FetchImages = $true
}

Step "1/6 The kit's own files (predeployment\kit)"
New-Item -ItemType Directory -Force $kitDir, $app, "$kitDir\docs", "$kitDir\nginx\certs", "$kitDir\ca" | Out-Null
# /E: copy new and changed files, never delete (the kit also holds the images, the wheels and the code).
robocopy $template $kitDir /E /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Fail "Copying predeployment\kit failed (robocopy exit code $LASTEXITCODE)." }
Copy-Item -Force deployment\nginx\nginx.conf "$kitDir\nginx\nginx-docker.conf"
foreach ($doc in "SETTINGS.md", "LDAP_IT_MANUAL.md", "oracle-migration.md", "IT_REQUEST.md") { Copy-Item -Force "docs\$doc" "$kitDir\docs\" }
Write-Host "install.sh, app.sh, README.txt, templates, nginx, docs: up to date."

Step "2/6 Python packages for the VM ($Platform)"
# pip evaluates markers for this Windows PC, so the Linux list is written without them (and without the -c line:
# the constraints are passed separately).
$requirements = Get-Content backend\requirements.txt | Where-Object { $_ -notmatch '^\s*-c\s' } |
    ForEach-Object { $_ -replace '\s*;\s*sys_platform\s*!=\s*"win32"', '' }
Write-Lf "$app\requirements-linux.txt" (($requirements -join "`n") + "`n")
Write-Lf "$app\constraints.txt" ([IO.File]::ReadAllText("$root\backend\constraints.txt"))
$arch = if ($Platform -eq "linux/arm64") { "aarch64" } else { "x86_64" }
$pipTarget = @("--only-binary=:all:", "--platform", "manylinux2014_$arch", "--platform", "manylinux_2_17_$arch",
               "--platform", "manylinux_2_28_$arch", "--python-version", "3.12", "--implementation", "cp", "--abi", "cp312")
$wheels = Join-Path $app "wheels"
$haveWheels = (Test-Path $wheels) -and (Get-ChildItem $wheels -Filter *.whl -ErrorAction SilentlyContinue)
if ($RebuildWheels -or -not $haveWheels) {
    if (Test-Path $wheels) {
        $other = Get-ChildItem $wheels -File | Where-Object { $_.Extension -ne ".whl" }
        if ($other) { Fail "$wheels holds files that are not wheels ($($other.Name -join ', ')): look and remove them first." }
        Get-ChildItem $wheels -Filter *.whl | Remove-Item -Force
    }
    Write-Host "Downloading the wheels from PyPI..."
    & $python -m pip download --disable-pip-version-check --quiet @pipTarget -r "$app\requirements-linux.txt" `
        -c "$app\constraints.txt" -d $wheels
    if ($LASTEXITCODE -ne 0) { Fail "pip could not download the wheels (internet? a package without a Linux wheel?)." }
}
$dry = Join-Path ([IO.Path]::GetTempPath()) ("kit-dry-run-" + [Guid]::NewGuid().ToString("N"))
& $python -m pip install --disable-pip-version-check --quiet --dry-run --no-index --find-links $wheels @pipTarget `
    --target $dry -r "$app\requirements-linux.txt" -c "$app\constraints.txt"
$dryOk = $LASTEXITCODE -eq 0
if (Test-Path $dry) { Remove-Item -Recurse -Force $dry }
if (-not $dryOk) { Fail "The kit's wheels do not satisfy backend\requirements.txt: run again with -RebuildWheels." }
Write-Host "$((Get-ChildItem $wheels -Filter *.whl).Count) wheels; pip confirms the VM's offline install finds every package."

Step "3/6 The app code (backend, frontend, db)"
# robocopy /MIR: copy new and changed files, delete what is gone. Exit codes below 8 are success. The same as the
# image takes (.dockerignore): no tests, dev files, local databases, settings or keys.
$skipDirs = @("tests", "__pycache__", ".pytest_cache", "htmlcov")
$skipFiles = @("*.pyc", "*.db", "*.db-wal", "*.db-shm", "*.db-journal", ".coverage", "*.env", "settings*.key",
               "requirements-dev.txt", "pytest.ini", "*.pem", "*.key", "*.crt", "*.cer", "*.p12", "*.pfx")
foreach ($top in "backend", "frontend", "db") {
    robocopy "$root\$top" "$app\$top" /MIR /XD @skipDirs /XF @skipFiles /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { Fail "Copying $top failed (robocopy exit code $LASTEXITCODE)." }
}
$schema = (Get-ChildItem "$app\db\oracle" -Filter "V*.sql" | Sort-Object Name | Select-Object -Last 1).BaseName
Write-Host "Copied. Latest Oracle schema script: $schema."

Step "4/6 Docker images ($Platform)"
foreach ($image in $baseImage, $nginxImage) {
    $tar = Join-Path $kitDir (($image -replace ':', '-') + ".tar")
    if ($FetchImages -or -not (Test-Path $tar)) {
        Write-Host "Fetching $image from Docker Hub..."
        & $python -I scripts\fetch_image.py $image $tar --platform $Platform
        if ($LASTEXITCODE -ne 0) { Fail "Could not fetch $image." }
    }
    # The image's own config says its CPU: refuse a kit whose images would not run on the VM.
    $manifest = (tar -xOf $tar manifest.json | Out-String) | ConvertFrom-Json
    $config = (tar -xOf $tar $manifest[0].Config | Out-String) | ConvertFrom-Json
    $tags = $manifest[0].RepoTags -join ", "
    if ("$($config.os)/$($config.architecture)" -ne $Platform -or $tags -ne $image) {
        Fail "$tar holds $tags for $($config.os)/$($config.architecture), not $image for $Platform. Run with -FetchImages."
    }
    Write-Host ("{0}: {1} MB, {2}" -f $image, [math]::Round((Get-Item $tar).Length / 1MB), $Platform)
}

Step "5/6 Linux line endings"
$textTypes = ".py", ".js", ".mjs", ".css", ".html", ".sql", ".txt", ".md", ".json", ".ini", ".cfg", ".svg", ".conf",
             ".sh", ".example", ".toml", ".yml", ".yaml", ".dockerignore", ""
$changed = 0
Get-ChildItem -Recurse -File -Force $kitDir |
    Where-Object { $_.Extension -in $textTypes -and $_.FullName -notlike "$wheels\*" -and $_.Name -ne "SHA256SUMS" } |
    ForEach-Object {
        $text = [IO.File]::ReadAllText($_.FullName)
        if ($text.Contains("`r`n")) { [IO.File]::WriteAllText($_.FullName, $text.Replace("`r`n", "`n")); $changed++ }
    }
Write-Host "Fixed in $changed file(s)."

Step "6/6 VERSION.txt, platform.txt, SHA256SUMS"
# Files that belong only on the VM (secrets, local choices, data): never summed, and reported if they are here.
$vmOnly = @("app.env", "ldap.env", "kit.conf", "jobs.log", "nginx/certs/server.crt", "nginx/certs/server.key")
$found = @($vmOnly | Where-Object { Test-Path (Join-Path $kitDir $_) })
$found += @(Get-ChildItem "$kitDir\ca" -File | Where-Object { $_.Name -ne "README.txt" } | ForEach-Object { "ca/$($_.Name)" })
if (Test-Path "$kitDir\backups") {
    $found += @(Get-ChildItem "$kitDir\backups" -File -Recurse | ForEach-Object { "backups/$($_.Name)" })
}
$stamp = Get-Date -Format "yyyy-MM-dd HH:mm"
$version = "Capability Portfolio Command kit, code copied $stamp. Latest Oracle schema script: $schema. " +
           "For $Platform; images $baseImage, $nginxImage."
Write-Lf "$kitDir\VERSION.txt" "$version`n"
Write-Lf $platformFile "$Platform`n"
$skip = @("SHA256SUMS") + $vmOnly + $found
$lines = Get-ChildItem -Recurse -File -Force $kitDir | Sort-Object FullName | ForEach-Object {
    $relative = $_.FullName.Substring($kitDir.Length + 1).Replace("\", "/")
    if ($relative -notin $skip -and $relative -notlike "backups/*") {
        "$((Get-FileHash -Algorithm SHA256 $_.FullName).Hash.ToLower())  $relative"
    }
}
Write-Lf "$kitDir\SHA256SUMS" (($lines -join "`n") + "`n")
$size = [math]::Round(((Get-ChildItem -Recurse -File -Force $kitDir | Measure-Object Length -Sum).Sum) / 1MB)

Write-Host ""
Write-Host $version -ForegroundColor Green
Write-Host "$($lines.Count) files summed; the kit is $size MB. Copy the whole $Kit folder to the VM and follow README.txt."
if ($found) {
    Write-Host ""
    Write-Host "WARNING: VM-only files are in the kit on this PC: $($found -join ', ')." -ForegroundColor Yellow
    Write-Host "They are not summed. app.env, ldap.env, server.key and backups hold secrets or data: remove them before copying the kit." -ForegroundColor Yellow
}
