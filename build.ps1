# Build in a disposable virtual environment. No machine-wide changes are made.
[CmdletBinding()]
param(
    [string]$Python = ".\.venv\Scripts\python.exe",
    [ValidateSet("onedir", "onefile", "both")][string]$Format = "onedir",
    [switch]$SkipTest
)
$ErrorActionPreference = "Stop"
$cache = $env:PYINSTALLER_CONFIG_DIR
$previousFormat = $env:FOCUSPICK_BUNDLE
Push-Location -LiteralPath $PSScriptRoot
try {
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $PSScriptRoot "build\cache"
    & $Python -m tools.prepare
    if ($LASTEXITCODE -ne 0) { throw "Could not prepare the icon and licenses." }
    $formats = if ($Format -eq "both") { "onedir", "onefile" } else { $Format }
    foreach ($kind in $formats) {
        $env:FOCUSPICK_BUNDLE = $kind
        & $Python -m PyInstaller --noconfirm --distpath "dist\$kind" --workpath "build\$kind" FocusPick.spec
        if ($LASTEXITCODE -ne 0) { throw "Package failed for $kind." }
        $relative = if ($kind -eq "onefile") { "FocusPick.exe" } else { "FocusPick\FocusPick.exe" }
        $binary = (Resolve-Path -LiteralPath "dist\$kind\$relative").Path
        if (!$SkipTest) {
            $p = Start-Process -FilePath $binary -ArgumentList "--self-test" -WindowStyle Hidden -PassThru -Wait
            if ($p.ExitCode -ne 0) { throw "Self-test failed ($kind), code $($p.ExitCode)." }
            Write-Output "Self-test passed ($kind)."
        }
        Write-Output $binary
    }
}
finally {
    $env:FOCUSPICK_BUNDLE = $previousFormat
    $env:PYINSTALLER_CONFIG_DIR = $cache
    Pop-Location
}
