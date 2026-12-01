param([Parameter(Mandatory)][string]$Reports)

$ErrorActionPreference = 'Stop'
$config = Get-Content -LiteralPath $Reports -Encoding utf8 -Raw | ConvertFrom-Json
$entry = Get-Content -LiteralPath .env.esa.local | Where-Object { $_ -match '^\s*ESA_ACCESS_TOKEN\s*=' } | Select-Object -First 1
$token = if ($env:ESA_ACCESS_TOKEN) { $env:ESA_ACCESS_TOKEN } elseif ($entry) { ($entry -split '=', 2)[1].Trim().Trim('"').Trim("'") }
if (-not $token) { throw 'No esa API token configured.' }
$env:ESA_ACCESS_TOKEN = $token
$headers = @{ Authorization = "Bearer $token" }
$api = 'https://api.esa.io/v1/teams/vdslab'
$python = './.venv/Scripts/python.exe'

foreach ($record in $config) {
    $folder = (Get-Item -LiteralPath $record.draft).Directory.FullName
    $publication = Join-Path $folder 'esa-publication.json'
    $prepared = Join-Path $folder 'esa-post.md'
    $article = $null
    $term = [Uri]::EscapeDataString($record.id)
    $articleSearch = Invoke-RestMethod -Uri "$api/posts?q=$term" -Headers $headers -TimeoutSec 25
    $existing = @($articleSearch.posts | Where-Object { $_.name -like "*$($record.id)*" })
    if ($existing.Count -gt 1) { throw "Multiple existing articles for $($record.id)." }
    if ($existing.Count -eq 1) { $article = $existing[0] }
    $attachmentLog = [ordered]@{}
    if (-not $article) {
        $bodyText = Get-Content -LiteralPath $record.draft -Encoding utf8 -Raw
        foreach ($image in $record.images) {
            $file = Get-Item -LiteralPath $image.path
            $imageHash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            try {
                $reply = Invoke-RestMethod -Method Post -Uri "$api/attachments" -Headers $headers -Form @{file = $file} -TimeoutSec 40
                $imageUrl = $reply.attachment.url
                if ($imageUrl -notlike 'https://img.esa.io/*') { throw 'No esa image URL returned.' }
                $attachmentLog[$image.key] = @{sha256 = $imageHash; url = $imageUrl}
                $bodyText = $bodyText.Replace("{{$($image.key)}}", "![$($image.alt)]($imageUrl)")
            } catch {
                $status = if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { 'unconfirmed' }
                $attachmentLog[$image.key] = @{sha256 = $imageHash; status = $status}
                $bodyText = $bodyText.Replace("{{$($image.key)}}", "（画像添付未確認。添付操作結果 $status）")
            }
        }
        if ($bodyText -match '\{\{[a-z0-9_-]+\}\}') { throw "Unresolved image placeholder for $($record.id)." }
        Set-Content -LiteralPath $prepared -Value $bodyText -Encoding utf8
        $createdUrl = & $python -B tools/post_esa_report.py --title "$($record.id) $($record.title)" --report $prepared
        if ($LASTEXITCODE -ne 0 -or $createdUrl -notmatch '^https://vdslab\.esa\.io/posts/\d+$') { throw "esa post unconfirmed for $($record.id)." }
        $number = ($createdUrl -split '/')[-1]
        $article = Invoke-RestMethod -Uri "$api/posts/$number" -Headers $headers -TimeoutSec 25
    } else {
        $article = Invoke-RestMethod -Uri "$api/posts/$($article.number)" -Headers $headers -TimeoutSec 25
    }
    $rendered = @([regex]::Matches($article.body_html, '<img\b[^>]+src="([^"]+)"') | ForEach-Object { $_.Groups[1].Value })
    $visible = @()
    foreach ($imageUrl in $rendered) {
        try {
            $view = Invoke-WebRequest -Uri $imageUrl -Method Head -TimeoutSec 15
            if ($view.StatusCode -eq 200 -and @($view.Headers.'Content-Type') -match '^image/') { $visible += $imageUrl }
        } catch { }
    }
    $result = [ordered]@{id = $record.id; url = $article.url; category = $article.category;
        captionsVerified = @($record.images | Where-Object { $article.body_md.Contains($_.caption) }).Count;
        expectedCaptions = @($record.images).Count; renderedImages = $rendered; retrievableImages = $visible; attached = $attachmentLog}
    $result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $publication -Encoding utf8
    $result | ConvertTo-Json -Depth 8
}
