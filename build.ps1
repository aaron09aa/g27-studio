$ErrorActionPreference = 'Stop'
$framework = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319'
$wpf = Join-Path $framework 'WPF'
$compiler = Join-Path $framework 'csc.exe'
$target = Join-Path $PSScriptRoot 'G27Studio.exe'
$theme = Join-Path $PSScriptRoot 'src\Theme.xaml'
$source = Join-Path $PSScriptRoot 'src\Studio.cs'
$icon = Join-Path $PSScriptRoot 'src\app.ico'
$refs = @('PresentationFramework.dll','PresentationCore.dll','WindowsBase.dll') | ForEach-Object { '/reference:' + (Join-Path $wpf $_) }
& $compiler /nologo /target:winexe /platform:x64 /optimize+ "/out:$target" "/win32icon:$icon" /reference:System.dll /reference:System.Core.dll /reference:System.Xaml.dll /reference:System.Web.Extensions.dll @refs "/resource:${theme},Theme.xaml" $source
if ($LASTEXITCODE -ne 0) { throw 'La compilación falló.' }
Write-Host "Compilado: $target"
