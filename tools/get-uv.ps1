# Fetches uv, the small program that sets up Python for Sonora, and checks that it is the right file.
param([string]$Url, [string]$Sha256, [string]$Target)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$archive = Join-Path (Split-Path $Target) 'uv.zip'
Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $archive
if ((Get-FileHash $archive -Algorithm SHA256).Hash -ne $Sha256) {
    Remove-Item $archive
    throw 'The download was damaged. Open start.bat again.'
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [IO.Compression.ZipFile]::OpenRead((Resolve-Path $archive))
try {
    $entry = $zip.Entries | Where-Object { $_.Name -eq 'uv.exe' } | Select-Object -First 1
    [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, (Join-Path (Get-Location) $Target), $true)
} finally {
    $zip.Dispose()
}
Remove-Item $archive
