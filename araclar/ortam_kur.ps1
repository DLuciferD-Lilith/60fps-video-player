<# Geliştirme ortamını kurar -> runtime\  /  Sets up the development environment.
   Python 3.14 (embeddable), requirements.txt paketleri ve LGPL libmpv indirilir (~1 GB disk).

     powershell -ExecutionPolicy Bypass -File araclar\ortam_kur.ps1

   mpv derlemesi sunucudan kalkmışsa: https://github.com/zhongfly/mpv-winbuild/releases adresinden güncel
   "mpv-dev-lgpl-x86_64-....7z" bağlantısını -MpvAdres, özetini -MpvOzet ile verin. #>
param(
    [string]$Hedef = (Join-Path (Split-Path $PSScriptRoot -Parent) 'runtime'),
    [string]$MpvAdres = 'https://github.com/zhongfly/mpv-winbuild/releases/download/2026-12-29-79b6025643/mpv-dev-lgpl-x86_64-20261229-git-79b6025643.7z',
    [string]$MpvOzet = 'e58e938cec92ae544b07a35388643a4a257247ebe6a902e9e1cbcc3acd680487'
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # PowerShell 5.1'de ilerleme çubuğu indirmeyi çok yavaşlatıyor
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$kok = Split-Path $PSScriptRoot -Parent
$vs = Join-Path $Hedef 'vs'
$mpv = Join-Path $Hedef 'mpv'
$inen = Join-Path $Hedef 'indirilen'
if (Test-Path $vs) { throw "$vs zaten var; önce adını değiştirin / already exists" }

function Get-Dosya($adres, $ad, $ozet) {
    $yol = Join-Path $inen $ad
    Write-Host "İndiriliyor / Downloading: $ad"
    Invoke-WebRequest -Uri $adres -OutFile $yol -UseBasicParsing
    if ($ozet -and (Get-FileHash $yol -Algorithm SHA256).Hash -ne $ozet) { throw "SHA256 tutmuyor / mismatch: $ad" }
    return $yol
}
function Invoke-Program {
    $program, $degiskenler = $args
    & $program @degiskenler
    if ($LASTEXITCODE -ne 0) { throw "Hata / Failed ($LASTEXITCODE): $program" }
}

New-Item -ItemType Directory -Force $vs, $mpv, $inen | Out-Null
$zip = Get-Dosya 'https://www.python.org/ftp/python/3.14.0/python-3.14.0-embed-amd64.zip' 'python.zip' '8d4d3590c10449d78aa4375f534e6d5f3027d67fdc362dd1a882279db6f90fdf'
Expand-Archive $zip $vs
[IO.File]::WriteAllLines((Join-Path $vs 'python314._pth'), [string[]]('python314.zip', '.', 'Lib\site-packages'))
$py = Join-Path $vs 'python.exe'

$pip = Get-Dosya 'https://bootstrap.pypa.io/get-pip.py' 'get-pip.py' $null
Invoke-Program $py $pip --no-warn-script-location --disable-pip-version-check
Invoke-Program $py -m pip install --only-binary :all: --no-warn-script-location --disable-pip-version-check -r (Join-Path $kok 'requirements.txt')

# TensorRT for RTX, Türkçe karakterli yollarda yalnızca UTF-8 kod sayfalı süreçte çalışıyor
foreach ($ad in 'python', 'pythonw') {
    Invoke-Program $py (Join-Path $PSScriptRoot 'manifest_utf8.py') (Join-Path $vs "$ad.exe") (Join-Path $vs "${ad}_utf8.exe") | Out-Null
}

$arsiv = Get-Dosya $MpvAdres 'mpv.7z' $MpvOzet
Invoke-Program (Join-Path $env:SystemRoot 'System32\tar.exe') -xf $arsiv -C $mpv libmpv-2.dll
Write-Host "Hazır / Ready. Başlatmak için / Run: 'Akici Oynatici.bat'"
