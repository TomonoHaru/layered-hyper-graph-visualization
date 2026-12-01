$ErrorActionPreference = 'Stop'

$articleMap = @(
    @{ Letter = 'a'; Number = 9288; Images = 1; Previous = 'figure-01/esa-post.md' },
    @{ Letter = 'b'; Number = 9289; Images = 2; Previous = 'run-02/esa-post.md'; Lead = '局所整形は各90秒、39色探索は300秒、保存済み全面整形の監査は540秒を上限とした。決定的な全8ジョブが約55秒で終了した。' },
    @{ Letter = 'c'; Number = 9291; Images = 3; Previous = 'run-07/esa-post.md'; Lead = '配置 seed は0。固定図120秒、技術監査120秒、全体300秒の予算で更新版は約29秒で終了した。' },
    @{ Letter = 'd'; Number = 9290; Images = 2; Previous = 'internal/esa-post-with-attachments.md'; Lead = '設問固定の seed は17。方位45°・仰角35°、1問60秒とした。共有判定の正答率は全提示、誤認率は全負例を分母にし、正答時の時間には該当件数を添える。' }
)
$entry = Get-Content -LiteralPath .env.esa.local | Where-Object { $_ -match '^\s*ESA_ACCESS_TOKEN\s*=' } | Select-Object -First 1
$token = if ($env:ESA_ACCESS_TOKEN) { $env:ESA_ACCESS_TOKEN } elseif ($entry) { ($entry -split '=', 2)[1].Trim().Trim('"').Trim("'") }
if (-not $token) { throw 'No esa API token configured.' }
$headers = @{ Authorization = "Bearer $token" }
$api = 'https://api.esa.io/v1/teams/vdslab'
$github = 'https://github.com/vdslab/theme2026-dan/blob/codex/visnotes-agenda-9287'
$output = 'results/experiments/visnotes_agenda_d_01/internal/report-revision-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
New-Item -Path $output -ItemType Directory -ErrorAction Stop | Out-Null

function Normalize-Markdown([string]$markdown) {
    return $markdown.Replace("`r`n", "`n").Trim()
}

function Attachment-Urls([string]$markdown) {
    [regex]::Matches($markdown, '!\[[^\]]*\]\((https://img\.esa\.io/[^)\s]+)\)') |
        ForEach-Object { $_.Groups[1].Value }
}

$revisions = foreach ($record in $articleMap) {
    $number = $record.Number
    $id = "visnotes_agenda_$($record.Letter)_01"
    $folder = "results/experiments/$id"
    $articleUri = "$api/posts/$number"
    $posted = Invoke-RestMethod -Uri $articleUri -Headers $headers -TimeoutSec 25
    if ($posted.name -notlike "$id*" -or $posted.category -ne 'ゼミ/大学院/dan') { throw "Unexpected article #$number." }
    $oldBody = Normalize-Markdown $posted.body_md
    $oldImages = @(Attachment-Urls $oldBody)
    if ($oldImages.Count -ne $record.Images) { throw "Unexpected image count in article #$number." }
    $source = Normalize-Markdown (Get-Content -LiteralPath "$folder/report.md" -Raw -Encoding utf8)
    $source = $source.Replace("../../../experiments/$id/README.md", "$github/experiments/$id/README.md")
    $start = $source.IndexOf("## 問題`n")
    $end = $source.IndexOf("## 結果と判断`n")
    if ($start -lt 0 -or $end -le $start) { throw "Missing edited sections for #$number." }
    $explanation = $source.Substring($start, $end - $start).Trim()
    Set-Content -LiteralPath "$output/$number-before.md" -Value $oldBody -Encoding utf8
    if (-not $oldBody.Contains($explanation)) {
        if ($oldBody.Contains("## アプローチ`n")) { throw "Article #$number already has a different approach section." }
        $parts = $oldBody -split "`n`n", 3
        $previous = Normalize-Markdown (Get-Content -LiteralPath "$folder/$($record.Previous)" -Raw -Encoding utf8)
        $previousParts = $previous -split "`n`n", 3
        if ($parts.Count -ne 3 -or $parts[1] -ne $previousParts[1]) { throw "Opening of #$number was edited externally." }
        $lead = if ($record.Lead) { $record.Lead } else { $parts[1] }
        $proposedBody = @($parts[0], $explanation, '## 結果と判断', $lead, $parts[2],
            "[A〜Dの全体報告]($github/docs/visnotes-agenda-implementation.md)") -join "`n`n"
        Set-Content -LiteralPath "$output/$number-proposed.md" -Value $proposedBody -Encoding utf8
        $payload = @{ post = @{ body_md = $proposedBody; message = '問題と比較のアプローチを冒頭に記載' } } | ConvertTo-Json -Depth 3 -Compress
        Invoke-RestMethod -Uri $articleUri -Method Patch -Headers $headers -ContentType 'application/json; charset=utf-8' `
            -Body ([Text.Encoding]::UTF8.GetBytes($payload)) -TimeoutSec 30 | Out-Null
    } else {
        $proposedBody = $oldBody
    }
    $verified = Invoke-RestMethod -Uri $articleUri -Headers $headers -TimeoutSec 25
    $newBody = Normalize-Markdown $verified.body_md
    if ($newBody -ne $proposedBody) { throw "Updated content differs in article #$number." }
    $newImages = @(Attachment-Urls $newBody)
    if (($newImages -join "`n") -ne ($oldImages -join "`n")) { throw "Attachments changed in article #$number." }
    $caption = @{
        a = @('**Fig. 3**')
        b = @('**Fig. 2**','**非所属点の包含例**')
        c = @('**Fig. 1**','**密集時の例**','**奥行きの実画面**')
        d = @('**共有判定**','**追跡**')
    }
    foreach ($label in $caption[$record.Letter]) {
        if (-not $newBody.Contains($label)) { throw "Caption missing in article #$number." }
    }
    foreach ($imageUrl in $newImages) {
        if (-not $verified.body_html.Contains($imageUrl)) { throw "Image is missing from rendered article #$number." }
    }
    Set-Content -LiteralPath "$output/$number-after.md" -Value $newBody -Encoding utf8
    $summary = [ordered]@{ url = $verified.url; updatedAt = $verified.updated_at; imageCount = $newImages.Count; captions = $caption[$record.Letter] }
    $summary | ConvertTo-Json | Set-Content -LiteralPath "$output/$number-verification.json" -Encoding utf8
    Write-Host "$($verified.url) $($newImages.Count) images verified"
    $summary
}
$revisions | ConvertTo-Json -Depth 4
