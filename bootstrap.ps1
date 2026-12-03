$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$lock = Get-Content (Join-Path $PSScriptRoot 'dependencies.lock.json') -Raw | ConvertFrom-Json
$cache = Join-Path $PSScriptRoot '.cache'
New-Item -ItemType Directory -Force $cache | Out-Null
foreach ($name in @('python','sdl','vgamepad')) {
    $dependency = $lock.$name
    $file = Join-Path $cache ($name + '.download')
    if (!(Test-Path -LiteralPath $file)) {
        Invoke-WebRequest -UseBasicParsing -Uri $dependency.url -OutFile $file
    }
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $dependency.sha256) {
        throw "SHA256 mismatch: $name. Remove the cached download and retry."
    }
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$runtime = Join-Path $PSScriptRoot 'runtime'
New-Item -ItemType Directory -Force $runtime | Out-Null
$archive = [IO.Compression.ZipFile]::OpenRead((Join-Path $cache 'python.download'))
try {
    foreach ($entry in $archive.Entries) {
        if ($entry.Name -ne $entry.FullName) { throw 'Unexpected Python archive path' }
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, (Join-Path $runtime $entry.Name), $true)
    }
} finally { $archive.Dispose() }
& (Join-Path $runtime 'python.exe') (Join-Path $PSScriptRoot 'scripts\prepare_dependencies.py')
if ($LASTEXITCODE -ne 0) { throw 'Dependency extraction failed' }
Write-Host 'Dependencies verified. No driver installer was executed.'
