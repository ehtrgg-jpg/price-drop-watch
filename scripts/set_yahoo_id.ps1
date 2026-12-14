# Yahoo! の Client ID を、この PC のユーザー環境変数 YAHOO_APP_ID に保存する。
# 入力ウィンドウに貼り付けるだけ。値は画面にもファイルにも残さない。
Add-Type -AssemblyName Microsoft.VisualBasic
$v = [Microsoft.VisualBasic.Interaction]::InputBox("Yahoo! の画面でコピーした Client ID を貼り付けて OK を押してください。", "値下げウォッチ：Client ID の登録", "")
$v = $v.Trim()
if (-not $v) { Write-Output "キャンセルされました。何も保存していません。"; exit 1 }
if ($v -match '\s|\(|Environment') { Write-Output "Client ID ではない文字列のようです。保存していません。もう一度やり直してください。"; exit 1 }
[Environment]::SetEnvironmentVariable('YAHOO_APP_ID', $v, 'User')
Write-Output ("保存しました（{0} 文字）。このウィンドウは閉じてかまいません。" -f $v.Length)
