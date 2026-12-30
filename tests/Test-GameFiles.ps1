#requires -Version 7.4
param(
    [Parameter(Mandatory)] [string]$GameDir,
    [Parameter(Mandatory)] [string]$PackageRoot
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$null = [Reflection.Assembly]::LoadFrom((Join-Path $GameDir 'Barotrauma.dll'))
$before = [Environment]::CurrentDirectory
try {
    [Environment]::CurrentDirectory = $GameDir
    $manifests = @(Get-ChildItem -LiteralPath $PackageRoot -Recurse -Filter filelist.xml -File)
    if (!$manifests) { throw '没有待检查的蓝图包。' }
    foreach ($manifest in $manifests) {
        $package = [Barotrauma.ContentPackage]::TryLoad($manifest.FullName)
        if (!$package.IsSuccess -or $package.Value.FatalLoadErrors.Length) { throw "加载失败 $manifest" }
        $files = @($package.Value.AllFiles)
        if ($files.Count -ne 1) { throw "蓝图包内容数量错误 $manifest" }
        $file = $files[0].Path.FullPath
        $doc = [Barotrauma.SubmarineInfo]::OpenFile($file)
        if (!$doc -or $doc.Root.Name.LocalName -ne 'Submarine') { throw "无法解压 $file" }
        $info = [Barotrauma.SubmarineInfo]::new($file, '', $doc.Root, $true, $false)
        if ($info.IsFileCorrupted -or $info.Name -cne $package.Value.Name) { throw "蓝图名称或数据错误 $file" }
        $kind = $info.Type.ToString()
        $expected = switch ($kind) {
            'Player' { 'SubmarineFile' }
            'Ruin' { 'OutpostModuleFile' }
            'AIControlled' { 'NonPlayerSubmarineFile' }
            default { $kind + 'File' }
        }
        if ($expected -cne $files[0].GetType().Name) { throw "文件类型错误 $file" }
        if ($kind -cne $doc.Root.Attribute('type').Value) { throw "蓝图类型不符 $file" }
        if ($info.Name -match 'Shuttle' -and !$info.HasTag([Barotrauma.SubmarineTag]::Shuttle)) {
            throw "穿梭艇没有 Shuttle 标签 $file"
        }
        if (!$doc.Root.Element('Hull') -or !$doc.Root.Element('Item')) { throw "未读到测试编辑内容 $file" }
        Write-Output "$($info.Name) $kind $expected"
    }
}
finally {
    [Environment]::CurrentDirectory = $before
}
