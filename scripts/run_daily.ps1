# 毎朝この PC で Yahoo!ショッピングのランキングを取得し、GitHub に送る。
# サイトの作成と公開は GitHub Actions（build-and-deploy）が push を受けて行う。
# Client ID はユーザー環境変数 YAHOO_APP_ID から読む（このファイルには書かない）。
# タスクスケジューラから: powershell -NoProfile -ExecutionPolicy Bypass -File <このファイル>

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

$logDir = Join-Path $repo 'logs'
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir ("{0:yyyy-MM-dd}.log" -f (Get-Date))
Start-Transcript -Path $log -Append | Out-Null

function Invoke-Step($name, [scriptblock]$cmd) {
    Write-Output "== $name"
    & $cmd
    if ($LASTEXITCODE -ne 0) { throw "$name failed (exit $LASTEXITCODE)" }
}

try {
    if (-not $env:YAHOO_APP_ID) {
        $env:YAHOO_APP_ID = [Environment]::GetEnvironmentVariable('YAHOO_APP_ID', 'User')
    }
    if (-not $env:YAHOO_APP_ID) { throw 'YAHOO_APP_ID が設定されていません' }

    Invoke-Step 'git pull' { git pull --rebase --quiet origin main }
    Invoke-Step 'fetch'    { python src/fetch.py }
    Invoke-Step 'history'  { python src/history.py }
    # 定番品の最安値。失敗してもランキングの公開は止めない
    Write-Output '== watch'
    python src/watch.py
    if ($LASTEXITCODE -ne 0) { Write-Output '== watch failed（ランキングだけ公開を続ける）'; python src/watch.py --rebuild }
    Invoke-Step 'test'     { python -m unittest discover -s tests }

    git add -A data/snapshots data/price_history.json data/watch data/watch_history.json
    git diff --cached --quiet
    if ($LASTEXITCODE -eq 0) {
        Write-Output '== 変更なし（今日のスナップショットは取得済み）'
    } else {
        Invoke-Step 'commit' { git commit -q -m ("data: snapshot {0:yyyy-MM-dd}" -f (Get-Date)) }
        Invoke-Step 'push'   { git push -q origin main }
    }
    Write-Output '== OK'
    $code = 0
} catch {
    Write-Output "== FAILED: $_"
    $code = 1
} finally {
    Stop-Transcript | Out-Null
}
exit $code
