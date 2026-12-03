$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'build.ps1')
& (Join-Path $PSScriptRoot 'runtime\python.exe') (Join-Path $PSScriptRoot 'tests\test_studio.py')
if ($LASTEXITCODE -ne 0) { throw 'Tests failed; package was not created.' }
$dist = Join-Path $PSScriptRoot 'dist'
New-Item -ItemType Directory -Force $dist | Out-Null
$zip = Join-Path $dist 'G27Studio-windows-x64.zip'
Add-Type -AssemblyName System.IO.Compression.FileSystem
Add-Type -AssemblyName System.IO.Compression
$stream = [System.IO.File]::Open($zip, [System.IO.FileMode]::Create)
$archive = New-Object System.IO.Compression.ZipArchive($stream, [System.IO.Compression.ZipArchiveMode]::Create)
try {
    $files = @((Join-Path $PSScriptRoot 'G27Studio.exe'), (Join-Path $PSScriptRoot 'README.md'), (Join-Path $PSScriptRoot 'README.es.md'), (Join-Path $PSScriptRoot 'LICENSE'), (Join-Path $PSScriptRoot 'SECURITY.md'), (Join-Path $PSScriptRoot 'CHANGELOG.md'), (Join-Path $PSScriptRoot 'dependencies.lock.json'), (Join-Path $PSScriptRoot 'VALIDATION.md'), (Join-Path $PSScriptRoot 'THIRD_PARTY_NOTICES.md'))
    foreach ($folder in @('backend','runtime','licenses','docs')) {
        $files += Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot $folder) -File -Recurse | Where-Object { $_.FullName -notmatch '[\\/]__pycache__[\\/]' } | Select-Object -ExpandProperty FullName
    }
    foreach ($file in $files) {
        if ($file -match '(?i)(settings|g27_map|backup|\.msi$|\.log$|\.pfx$|\.pem$)') { throw "Forbidden package file: $file" }
        $relative = $file.Substring($PSScriptRoot.Length + 1).Replace('\','/')
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $file, ('G27Studio/' + $relative), [System.IO.Compression.CompressionLevel]::Optimal) | Out-Null
    }
} finally { $archive.Dispose(); $stream.Dispose() }
Write-Host "Package: $zip"

$hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
[IO.File]::WriteAllText((Join-Path $dist 'SHA256SUMS.txt'), ($hash + '  G27Studio-windows-x64.zip' + [Environment]::NewLine))
