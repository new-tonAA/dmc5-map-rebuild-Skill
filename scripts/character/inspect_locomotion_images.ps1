param([Parameter(Mandatory=$true)][string]$WorkRoot)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$root = (Resolve-Path -LiteralPath $WorkRoot).Path
$runtime = Get-Content -LiteralPath (Join-Path $root 'ue_validate_locomotion_final_result.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$preview = Get-Content -LiteralPath (Join-Path $root 'ue_render_materials_result.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$checks = @()
foreach ($capture in @($runtime.captures) + @($preview.captures) + @($runtime.videoFrames)) {
    $image = [System.Drawing.Bitmap]::FromFile($capture.path)
    try {
        $rectangle = [System.Drawing.Rectangle]::new(0, 0, $image.Width, $image.Height)
        $data = $image.LockBits($rectangle, [System.Drawing.Imaging.ImageLockMode]::ReadOnly, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        try {
            $bytes = [byte[]]::new([Math]::Abs($data.Stride) * $image.Height)
            [System.Runtime.InteropServices.Marshal]::Copy($data.Scan0, $bytes, 0, $bytes.Length)
        } finally { $image.UnlockBits($data) }
        $visible = 0
        $saturated = 0
        for ($pixel = 0; $pixel -lt $bytes.Length; $pixel += 64) {
            $maximum = [Math]::Max($bytes[$pixel], [Math]::Max($bytes[$pixel + 1], $bytes[$pixel + 2]))
            if ($maximum -gt 12) { $visible++ }
            if ($bytes[$pixel] -gt 245 -and $bytes[$pixel + 1] -gt 245 -and $bytes[$pixel + 2] -gt 245) { $saturated++ }
        }
        if ($visible -lt 1000 -or $image.Width -ne 768 -or $image.Height -ne 960) { throw ('Empty or invalid image: ' + $capture.path) }
        if ($capture.name -like 'FixedLit*' -and $saturated / [Math]::Max(1, $visible) -gt 0.2) { throw ('Overexposed capture: ' + $capture.path) }
        $checks += [PSCustomObject]@{ path = $capture.path; visibleSamples = $visible; saturatedSamples = $saturated;
            width = $image.Width; height = $image.Height; sha256 = (Get-FileHash -LiteralPath $capture.path).Hash }
    } finally { $image.Dispose() }
}
foreach ($targetState in @('WalkStart', 'RunStart', 'Idle')) {
    $transition = $null
    for ($index = 1; $index -lt $runtime.samples.Count; $index++) {
        if ($runtime.samples[$index].state -eq $targetState -and $runtime.samples[$index - 1].state -ne $targetState) {
            $transition = $runtime.samples[$index]
            break
        }
    }
    if (-not $transition) { throw ('Transition not found: ' + $targetState) }
    $sheet = [System.Drawing.Bitmap]::new(3072, 1000)
    $graphics = [System.Drawing.Graphics]::FromImage($sheet)
    $font = [System.Drawing.Font]::new('Arial', 20)
    try {
        $graphics.Clear([System.Drawing.Color]::Black)
        $column = 0
        foreach ($offset in @(-0.1, 0.0, 0.1, 0.25)) {
            $targetTime = $transition.worldTime + $offset
            $frame = $runtime.videoFrames | Sort-Object @{Expression = { [Math]::Abs($_.worldTime - $targetTime) }} | Select-Object -First 1
            $image = [System.Drawing.Bitmap]::FromFile($frame.path)
            try {
                $rectangle = [System.Drawing.Rectangle]::new(0, 0, $image.Width, $image.Height)
                $data = $image.LockBits($rectangle, [System.Drawing.Imaging.ImageLockMode]::ReadWrite, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
                try {
                    $bytes = [byte[]]::new([Math]::Abs($data.Stride) * $image.Height)
                    [System.Runtime.InteropServices.Marshal]::Copy($data.Scan0, $bytes, 0, $bytes.Length)
                    for ($alphaIndex = 3; $alphaIndex -lt $bytes.Length; $alphaIndex += 4) { $bytes[$alphaIndex] = 255 }
                    [System.Runtime.InteropServices.Marshal]::Copy($bytes, 0, $data.Scan0, $bytes.Length)
                } finally { $image.UnlockBits($data) }
                $graphics.DrawImageUnscaled($image, $column * 768, 40)
                $label = $targetState + ' t=' + [string][Math]::Round($frame.worldTime - $transition.worldTime, 3) + 's'
                $graphics.DrawString($label, $font, [System.Drawing.Brushes]::White, $column * 768 + 8, 5)
            } finally { $image.Dispose() }
            $column++
        }
        $sheet.Save((Join-Path $root ('ue_pie_locomotion_final\Transition_' + $targetState + '.png')), [System.Drawing.Imaging.ImageFormat]::Png)
    } finally { $font.Dispose(); $graphics.Dispose(); $sheet.Dispose() }
}
$checks | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $root 'locomotion_image_checks.json') -Encoding UTF8
'PASS: ' + $checks.Count + ' images; original 768x960 resolution, nonempty and lit captures not overexposed.'
