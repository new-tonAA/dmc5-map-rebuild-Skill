param([Parameter(Mandatory=$true)][string]$WorkRoot, [string]$ResultFile='ue_chain_source_result_final60_retry.json')
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$root = (Resolve-Path -LiteralPath $WorkRoot).Path
$runtime = Get-Content -LiteralPath (Join-Path $root $ResultFile) -Raw -Encoding UTF8 | ConvertFrom-Json
$checks = @()
foreach ($frame in @($runtime.captures) + @($runtime.videoFrames)) {
    $image = [System.Drawing.Bitmap]::FromFile($frame.path)
    try {
        $rectangle = [System.Drawing.Rectangle]::new(0, 0, $image.Width, $image.Height)
        $data = $image.LockBits($rectangle, [System.Drawing.Imaging.ImageLockMode]::ReadOnly, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        try {
            $bytes = [byte[]]::new([Math]::Abs($data.Stride) * $image.Height)
            [System.Runtime.InteropServices.Marshal]::Copy($data.Scan0, $bytes, 0, $bytes.Length)
        } finally { $image.UnlockBits($data) }
        $visible = 0
        for ($pixel = 0; $pixel -lt $bytes.Length; $pixel += 64) {
            if ([Math]::Max($bytes[$pixel], [Math]::Max($bytes[$pixel + 1], $bytes[$pixel + 2])) -gt 12) { $visible++ }
        }
        if ($visible -lt 500 -or $image.Width -ne 768 -or $image.Height -ne 960) { throw ('Empty or invalid capture: ' + $frame.path) }
        $checks += [PSCustomObject]@{ path = $frame.path; visibleSamples = $visible; width = $image.Width; height = $image.Height;
            sha256 = (Get-FileHash -LiteralPath $frame.path).Hash }
    } finally { $image.Dispose() }
}
$jobs = Get-Content -LiteralPath (Join-Path $root 'delivery\contact_sheet_jobs.json') -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($group in ($jobs | Group-Object { $_.style + '_' + $_.stage })) {
    $sheet = [System.Drawing.Bitmap]::new(3072, 1000)
    $graphics = [System.Drawing.Graphics]::FromImage($sheet)
    $font = [System.Drawing.Font]::new('Arial', 20)
    try {
        $graphics.Clear([System.Drawing.Color]::Black)
        for ($column = 0; $column -lt $group.Group.Count; $column++) {
            $job = $group.Group[$column]
            $image = [System.Drawing.Bitmap]::FromFile($job.path)
            try {
                $rectangle = [System.Drawing.Rectangle]::new(0, 0, $image.Width, $image.Height)
                $data = $image.LockBits($rectangle, [System.Drawing.Imaging.ImageLockMode]::ReadWrite, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
                try {
                    $bytes = [byte[]]::new([Math]::Abs($data.Stride) * $image.Height)
                    [System.Runtime.InteropServices.Marshal]::Copy($data.Scan0, $bytes, 0, $bytes.Length)
                    for ($pixel = 3; $pixel -lt $bytes.Length; $pixel += 4) { $bytes[$pixel] = 255 }
                    [System.Runtime.InteropServices.Marshal]::Copy($bytes, 0, $data.Scan0, $bytes.Length)
                } finally { $image.UnlockBits($data) }
                $graphics.DrawImageUnscaled($image, $column * 768, 40)
                $graphics.DrawString(($job.stage + ' ' + [Math]::Round($job.relativeTime, 3) + 's'), $font,
                    [System.Drawing.Brushes]::White, $column * 768 + 8, 5)
            } finally { $image.Dispose() }
        }
        $sheet.Save((Join-Path $root ('delivery\' + $group.Name + '_phases.png')), [System.Drawing.Imaging.ImageFormat]::Png)
    } finally { $font.Dispose(); $graphics.Dispose(); $sheet.Dispose() }
}
$checks | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $root 'chain_image_checks.json') -Encoding UTF8
'PASS: ' + $checks.Count + ' original-resolution source-material captures contain visible RGB.'
