#requires -Version 7.4
param(
    [Parameter(Mandatory)][string]$SavePath,
    [Parameter(Mandatory)][string]$GameDir,
    [Parameter(Mandatory)][string]$SubDir
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
trap {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}

$GameDir = (Resolve-Path -LiteralPath $GameDir).Path
$SavePath = (Resolve-Path -LiteralPath $SavePath).ProviderPath
$SubDir = [IO.Path]::GetFullPath($SubDir, $PWD.Path)
$null = [Reflection.Assembly]::LoadFrom("$GameDir\Barotrauma.dll")

function Get-CampaignMode([Xml.Linq.XElement]$Session) {
    switch ($Session.Attribute('ismultiplayer').Value) {
        'true' { return 'multiplayer' }
        'false' { return 'singleplayer' }
    }
    foreach ($element in $Session.Elements()) {
        switch ($element.Name.LocalName) {
            'MultiPlayerCampaign' { return 'multiplayer' }
            'SinglePlayerCampaign' { return 'singleplayer' }
            'GameMode' { return 'singleplayer' }
        }
    }
    return 'unknown'
}

$previousDir = [Environment]::CurrentDirectory
try {
    [Environment]::CurrentDirectory = $GameDir
    $payload = Join-Path $SubDir 'campaign'
    try { [Barotrauma.SaveUtil]::DecompressToDirectory($SavePath, $payload) }
    catch { throw '无法解压这份存档，请选择完整的《潜渊症》战役存档。' }

    $xmlError = $null
    $session = [Barotrauma.XMLExtensions]::TryLoadXml("$payload\gamesession.xml", [ref]$xmlError).Root
    if ($session.Name.LocalName -ne 'Gamesession') { throw '存档中的 gamesession.xml 缺失或无法读取。' }
    $name = $session.Attribute('submarine').Value
    if (!$name -or $name.IndexOfAny([IO.Path]::GetInvalidFileNameChars()) -ge 0) { throw '存档中的主艇名称无效' }
    $shipPath = "$payload\$name.sub"
    if (![IO.File]::Exists($shipPath)) { throw "存档中找不到当前主艇「$name」。" }
    try {
        $doc = [Barotrauma.SubmarineInfo]::OpenFile($shipPath)
        if (!$doc -or $doc.Root.Name.LocalName -ne 'Submarine' -or $doc.Root.Attribute('name').Value -cne $name) {
            throw '主艇名称与存档记录不符。'
        }
        $info = [Barotrauma.SubmarineInfo]::new($shipPath, '', $doc.Root, $true, $false)
        if ($info.IsFileCorrupted -or $info.Type -ne 'Player') { throw '主艇不是有效的玩家潜艇。' }
    }
    catch { throw "无法读取当前主艇「$name」，请检查存档中的潜艇文件。" }
    [IO.File]::Copy($shipPath, "$SubDir\main.sub")
    Get-CampaignMode $session
}
finally {
    [Environment]::CurrentDirectory = $previousDir
}
