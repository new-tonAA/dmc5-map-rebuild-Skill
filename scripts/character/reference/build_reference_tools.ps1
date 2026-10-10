param(
    [Parameter(Mandatory=$true)][string]$WorkRoot,
    [Parameter(Mandatory=$true)][string]$VCVars,
    [Parameter(Mandatory=$true)][string]$DiaSdk
)
$ErrorActionPreference = 'Stop'
$output = [IO.Path]::GetFullPath($WorkRoot)
$source = $PSScriptRoot
if ($output.StartsWith([IO.Path]::GetFullPath((Join-Path $source '..\..\..')), [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Build outputs must stay outside the skill'
}
New-Item -ItemType Directory -Path $output -Force | Out-Null
$installer = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer'
$originalPath = $env:PATH
if (Test-Path -LiteralPath (Join-Path $installer 'vswhere.exe')) { $env:PATH = $installer + ';' + $env:PATH }
try {
foreach ($name in @('pdb_schema','pdb_gait_symbols','pdb_secondary_symbols')) {
    $command = 'call "' + $VCVars + '" >nul && cl /nologo /EHsc /std:c++17 /I"' + (Join-Path $DiaSdk 'include') + '" "' + (Join-Path $source ($name + '.cpp')) + '" /Fe:"' + (Join-Path $output ($name + '.exe')) + '" /Fo:"' + (Join-Path $output ($name + '.obj')) + '" ole32.lib oleaut32.lib'
    & $env:ComSpec /d /s /c $command
    if ($LASTEXITCODE -ne 0) { throw ('DIA tool build failed: ' + $name) }
}
} finally { $env:PATH = $originalPath }
