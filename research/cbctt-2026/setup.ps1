param(
    [string]$Distro = 'Ubuntu-26.04',
    [switch]$InstallSystemDependencies,
    [switch]$WithoutTuning
)
$ErrorActionPreference = 'Stop'
$linuxRoot = (& wsl.exe -d $Distro --exec wslpath -a -u $PSScriptRoot).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Cannot resolve the project path inside WSL.' }
if ($InstallSystemDependencies) {
    & wsl.exe -d $Distro -u root --exec bash "$linuxRoot/system-deps.sh"
    if ($LASTEXITCODE -ne 0) { throw 'System dependency installation failed.' }
}
$setupArgs = @('-d', $Distro, '--exec', 'bash', "$linuxRoot/setup.sh")
if ($WithoutTuning) { $setupArgs += '--without-tuning' }
& wsl.exe @setupArgs
if ($LASTEXITCODE -ne 0) { throw 'CB-CTT setup failed.' }
