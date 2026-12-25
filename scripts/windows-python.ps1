# PS 5.1: keep the executable and optional launcher arguments separate.
function Find-AssistantPython {
    foreach ($name in @("python.exe", "py.exe", "python3.exe")) {
        $prefix = @()
        if ($name -eq "py.exe") { $prefix = @("-3") }
        foreach ($candidate in @(Get-Command -Name $name -CommandType Application -All -ErrorAction SilentlyContinue)) {
            if (-not $candidate) { continue }
            $exe = $candidate.Source
            # Ignore the Microsoft Store app execution alias, not installed runtimes.
            if ($name -ne "py.exe" -and $exe -like "*\Microsoft\WindowsApps\python*.exe") { continue }
            try {
                $probe = & $exe @prefix -B -c "import sys; print(int(sys.version_info >= (3, 10)))" 2>$null
                if ($LASTEXITCODE -eq 0 -and "$probe" -eq "1") {
                    return [pscustomobject]@{ Exe = $exe; Prefix = $prefix }
                }
            } catch {
                # A stale launcher must not hide a working interpreter later in PATH.
                continue
            }
        }
    }
    throw "未找到可运行的 Python 3.10+。请先通过 https://www.python.org/downloads/windows/ 安装，重新打开终端再运行。"
}

function Invoke-AssistantPython($Runtime, [string[]]$Arguments) {
    $prefix = $Runtime.Prefix
    & $Runtime.Exe @prefix -B -X utf8 @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python 执行失败 (exit $LASTEXITCODE)，请查看上面的错误。" }
}
