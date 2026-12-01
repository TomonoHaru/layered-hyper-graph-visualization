$ErrorActionPreference = 'Stop'
$env:GIT_TERMINAL_PROMPT = '0'
$env:GCM_INTERACTIVE = 'never'
$remote = 'https://github.com/vdslab/theme2026-dan.git'
if ((git remote get-url --push new-origin) -ne $remote) { throw 'Unexpected review repository.' }
$base = 'codex/visnotes-research-agenda'
$head = 'codex/visnotes-agenda-9287'
$credentials = "protocol=https`nhost=github.com`npath=vdslab/theme2026-dan.git`n`n" | git credential fill
if ($LASTEXITCODE -ne 0) { throw 'Git Credential Manager has no authenticated GitHub session.' }
$credentialLine = $credentials | Where-Object { $_ -like 'password=*' } | Select-Object -First 1
if (-not $credentialLine) { throw 'No GitHub OAuth token available from Git Credential Manager.' }
$token = $credentialLine.Substring('password='.Length).Trim()
$headers = @{Authorization = "Bearer $token"; Accept = 'application/vnd.github+json'; 'X-GitHub-Api-Version' = '2022-11-28'}
$api = 'https://api.github.com/repos/vdslab/theme2026-dan/pulls'

$notes = @'
esa #9287 の研究計画を、計画ブランチから実装しました。実装コード、検証手順、公開対象の図版と計測結果を含めます。

- Aでは公開3入力の既存180件と追加14件を再監査しました。同一機材での新規111件のうち110件の配置を照合し、TVCGのL1 LP 1件は35秒で打ち切りました。
- Bでは局所整形6配置・全面整形20配置・XYと境界順の24条件を照合しました。従来局所整形後の39色を独立に確認しました。
- Cでは実寸43パネルを照合しました。2体の独立ブラインドレビューの指摘からラベルの輪郭遮蔽を解消しました。Three.jsの項目1と9は未達です。固定主図の提案配置ではfirst-fitからの追加の判読性改善を確認できませんでした。
- Dでは共有判定16問と別の柱追跡8問を実装し、Chromeの96件の模擬回答で割付、再開、時間切れ、書き出しと採点を照合しました。依頼者の手元確認と参加者の実測は確認待ちです。
- Python の単体テスト123件が通過しました。

実験IDは `visnotes_agenda_a_01`、`visnotes_agenda_b_01`、`visnotes_agenda_c_01`、`visnotes_agenda_d_01`。コマンドと成果物は [実装と検証](https://github.com/vdslab/theme2026-dan/blob/codex/visnotes-agenda-9287/docs/visnotes-agenda-implementation.md) にあります。
'@

$escapedHead = [Uri]::EscapeDataString("vdslab:$head")
$escapedBase = [Uri]::EscapeDataString($base)
$drafts = @(Invoke-RestMethod -Uri "${api}?state=open&head=$escapedHead&base=$escapedBase" -Headers $headers -TimeoutSec 25)
if ($drafts.Count -gt 1) { throw 'Multiple pull requests match the intended branch pair.' }
if ($drafts.Count -eq 1 -and $drafts[0]) { $pull = $drafts[0] }
else {
    $payload = @{base = $base; head = $head; draft = $true;
        title = 'esa #9287 の研究計画を実装し、公開比較と実寸図を検証'; body = $notes} | ConvertTo-Json -Compress
    $pull = Invoke-RestMethod -Uri $api -Method Post -Headers $headers -ContentType 'application/json; charset=utf-8' `
        -Body ([Text.Encoding]::UTF8.GetBytes($payload)) -TimeoutSec 30
}
if ($pull.base.ref -ne $base -or $pull.head.ref -ne $head -or $pull.head.sha -ne (git rev-parse HEAD)) {
    throw 'GitHub pull request branch or commit differs from the verified local branch.'
}
$pull | Select-Object html_url,number,draft,state,@{Name='head';Expression={$_.head.sha}},@{Name='base';Expression={$_.base.ref}} | ConvertTo-Json
