#requires -Version 7.4
$ErrorActionPreference = 'Stop'
$temp = [IO.Directory]::CreateTempSubdirectory('SubStudio-Publish-').FullName
try {
    $out = Join-Path $temp 'publish'
    dotnet publish "$PSScriptRoot\SubStudio.csproj" -c Release --artifacts-path "$temp\artifacts" -o $out
    if ($LASTEXITCODE -ne 0) { throw "dotnet publish 失败（退出码 $LASTEXITCODE）" }
    $app = Join-Path $out 'SubStudio.exe'
    if (!(Test-Path -LiteralPath $app) -or @(Get-ChildItem -LiteralPath $out -File -Recurse).Count -ne 1) {
        throw '发布结果应为单个可执行文件。'
    }
    $target = Join-Path (Split-Path -Parent $PSScriptRoot) 'SubStudio.exe'
    Copy-Item -LiteralPath $app -Destination $target -PassThru
}
finally {
    $resolved = (Resolve-Path -LiteralPath $temp).Path
    if ([IO.Path]::GetDirectoryName($resolved) -eq [IO.Path]::TrimEndingDirectorySeparator([IO.Path]::GetTempPath()) -and
        [IO.Path]::GetFileName($resolved).StartsWith('SubStudio-Publish-')) {
        Remove-Item -LiteralPath $resolved -Recurse
    }
}
