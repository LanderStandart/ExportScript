param()
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$referenceRoot = Join-Path $projectRoot 'temp\native_service_build\net35\build\.NETFramework\v3.5'
if (-not (Test-Path -LiteralPath (Join-Path $referenceRoot 'mscorlib.dll'))) {
    throw 'Extract Microsoft.NETFramework.ReferenceAssemblies.net35 1.0.3 into temp/native_service_build/net35 first.'
}
$outputDir = Join-Path $projectRoot 'dist\native_service'
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
$compilerPath = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
$compilerArgs = @('/nologo','/noconfig','/nostdlib+','/target:exe','/platform:anycpu','/optimize+',('/out:' + (Join-Path $outputDir 'StandartExportService.exe')))
foreach ($assembly in @('mscorlib','System','System.Core','System.ServiceProcess','System.Web.Extensions')) {
    $compilerArgs += '/reference:' + (Join-Path $referenceRoot ($assembly + '.dll'))
}
$compilerArgs += Join-Path $projectRoot 'service\native\StandartExportService.cs'
& $compilerPath @compilerArgs
if ($LASTEXITCODE -ne 0) { throw 'Compilation failed' }
Copy-Item -LiteralPath (Join-Path $projectRoot 'service\native\StandartExportService.exe.config') -Destination $outputDir
& (Join-Path $outputDir 'StandartExportService.exe') --self-test
if ($LASTEXITCODE -ne 0) { throw 'Self tests failed' }
$nativeSources = Join-Path $outputDir 'service\native'
New-Item -ItemType Directory -Force -Path $nativeSources | Out-Null
foreach ($name in @('native_update.py','native_bridge.py','native_actions.py','log_files.py','StandartExportService.cs')) {
    Copy-Item -LiteralPath (Join-Path $projectRoot ('service\native\' + $name)) -Destination $nativeSources
}
Copy-Item -LiteralPath (Join-Path $projectRoot 'service\remote_control.py') -Destination (Join-Path $outputDir 'service')
Copy-Item -LiteralPath (Join-Path $projectRoot 'install_native_service.bat') -Destination $outputDir
Copy-Item -LiteralPath (Join-Path $projectRoot 'docs\native_service_legacy_windows.md') -Destination (Join-Path $outputDir 'README.md')
$archivePath = Join-Path $projectRoot 'dist\StandartExportService-native-net35.zip'
Compress-Archive -Path (Join-Path $outputDir '*') -DestinationPath $archivePath -Force
Write-Output ('Package: ' + $archivePath)
