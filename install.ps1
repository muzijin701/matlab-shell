#!/usr/bin/env pwsh
$ErrorActionPreference = "Stop"

$Repo = if ($env:MATLAB_SHELL_REPO) { $env:MATLAB_SHELL_REPO } else { "muzijin701/matlab-shell" }
$InstallDir = if ($env:MATLAB_SHELL_INSTALL_DIR) { $env:MATLAB_SHELL_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA "Programs\matlab-shell" }
$LocalArchive = $env:MATLAB_SHELL_ARCHIVE
$NoModifyPath = $env:MATLAB_SHELL_NO_MODIFY_PATH -eq "1"

$ArchRaw = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
if ($ArchRaw -eq "ARM64") {
    $Arch = "arm64"
} elseif ($ArchRaw -in @("AMD64", "x86_64")) {
    $Arch = "x86_64"
} else {
    throw "Unsupported Windows architecture '$ArchRaw'. No compatible release package is available."
}

$TempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("matlab-shell-install-" + [System.Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $TempDir | Out-Null

try {
    if ($LocalArchive) {
        $ArchivePath = (Resolve-Path $LocalArchive).Path
    } else {
        $ReleaseApi = "https://api.github.com/repos/$Repo/releases/latest"
        Write-Host "Fetching latest release metadata from $Repo..."
        $Release = Invoke-RestMethod -Uri $ReleaseApi -Headers @{ "User-Agent" = "matlab-shell-installer" }
        $Asset = $Release.assets | Where-Object { $_.name -match "windows-$Arch\.zip$" } | Select-Object -First 1
        if (-not $Asset -and $Arch -eq "arm64") {
            $BuildNumber = 0
            try {
                $BuildNumber = [int](Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion" -ErrorAction Stop).CurrentBuildNumber
            } catch {
                $BuildNumber = [System.Environment]::OSVersion.Version.Build
            }
            if ($BuildNumber -ge 22000) {
                $Asset = $Release.assets | Where-Object { $_.name -match "windows-x86_64\.zip$" } | Select-Object -First 1
                if ($Asset) {
                    Write-Host "Note: No native windows-arm64 package found; falling back to windows-x86_64 via Windows x64 emulation."
                }
            }
        }
        if (-not $Asset) {
            throw "No compatible Windows release asset found for architecture '$Arch' in latest release of $Repo."
        }
        $SumsAsset = $Release.assets | Where-Object { $_.name -eq "SHA256SUMS.txt" } | Select-Object -First 1
        if (-not $SumsAsset) {
            throw "No SHA256SUMS.txt asset found in latest release of $Repo."
        }

        $ArchivePath = Join-Path $TempDir $Asset.name
        $SumsPath = Join-Path $TempDir "SHA256SUMS.txt"
        Write-Host "Downloading $($Asset.name)..."
        Invoke-WebRequest -Uri $Asset.browser_download_url -OutFile $ArchivePath
        Invoke-WebRequest -Uri $SumsAsset.browser_download_url -OutFile $SumsPath

        $ExpectedHash = $null
        foreach ($line in (Get-Content -Path $SumsPath -Encoding UTF8)) {
            if ($line -match '^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$') {
                if ($Matches[2] -eq $Asset.name) {
                    $ExpectedHash = $Matches[1].ToLowerInvariant()
                    break
                }
            }
        }
        if (-not $ExpectedHash) {
            throw "Checksum entry for '$($Asset.name)' not found in SHA256SUMS.txt."
        }
        $ActualHash = (Get-FileHash -Algorithm SHA256 -Path $ArchivePath).Hash.ToLowerInvariant()
        if ($ActualHash -ne $ExpectedHash) {
            throw "SHA256 verification failed for $($Asset.name): expected $ExpectedHash, got $ActualHash."
        }
        Write-Host "Verified SHA256 checksum."
    }

    $ExtractDir = Join-Path $TempDir "unpacked"
    New-Item -ItemType Directory -Force -Path $ExtractDir | Out-Null
    Write-Host "Extracting archive..."
    Expand-Archive -Path $ArchivePath -DestinationPath $ExtractDir -Force

    foreach ($Executable in @("msh.exe", "matlab-shell.exe")) {
        if (-not (Test-Path -LiteralPath (Join-Path $ExtractDir $Executable) -PathType Leaf)) {
            throw "Archive verification failed: $Executable not found in extracted package."
        }
    }

    $Target = [System.IO.DirectoryInfo]($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($InstallDir))
    if (-not $Target.Parent) {
        throw "Use a dedicated installation subdirectory instead of the root directory."
    }
    $InstallDir = Join-Path $Target.Parent.FullName $Target.Name
    $BackupDir = $null
    $AllowedEntries = @("msh.exe", "matlab-shell.exe", "msh", "matlab-shell", "_internal", ".matlab-shell-install")
    if (Test-Path -LiteralPath $InstallDir) {
        $Existing = Get-Item -LiteralPath $InstallDir -Force
        if (-not $Existing.PSIsContainer -or ($Existing.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) {
            throw "Install path '$InstallDir' must be a directory that is not a link."
        }
        foreach ($item in (Get-ChildItem -Force -LiteralPath $InstallDir)) {
            if ($AllowedEntries -notcontains $item.Name) {
                throw "Refusing to overwrite directory '$InstallDir' containing unrelated entry '$($item.Name)'. Use a dedicated subdirectory."
            }
        }
        $BackupDir = "$InstallDir.bak-$([Guid]::NewGuid().ToString('N').Substring(0, 8))"
        [System.IO.Directory]::Move($InstallDir, $BackupDir)
    }

    Write-Host "Installing to $InstallDir..."
    $CreatedInstallDir = $false
    try {
        New-Item -ItemType Directory -Path $InstallDir | Out-Null
        $CreatedInstallDir = $true
        foreach ($item in (Get-ChildItem -Force -LiteralPath $ExtractDir)) {
            Copy-Item -LiteralPath $item.FullName -Destination $InstallDir -Recurse -Force
        }
        $MarkerPath = Join-Path $InstallDir ".matlab-shell-install"
        if (-not (Test-Path -LiteralPath $MarkerPath)) {
            Set-Content -LiteralPath $MarkerPath -Value "matlab-shell" -Encoding UTF8
        }
        $MshExe = Join-Path $InstallDir "msh.exe"
        if (-not (Test-Path -LiteralPath $MshExe -PathType Leaf)) {
            throw "Installation verification failed: $MshExe not found."
        }
    } catch {
        try {
            if ($CreatedInstallDir) {
                Remove-Item -LiteralPath $InstallDir -Recurse -Force
            }
            if ($BackupDir) {
                [System.IO.Directory]::Move($BackupDir, $InstallDir)
            }
        } catch {
            throw "Installation rollback failed for '$InstallDir' (backup: '$BackupDir'): $($_.Exception.Message)"
        }
        throw
    }
    if ($BackupDir) {
        Remove-Item -LiteralPath $BackupDir -Recurse -Force
    }

    if (-not $NoModifyPath) {
        $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
        $Entries = @()
        if ($UserPath) {
            $Entries = $UserPath -split ";" | Where-Object { $_ -ne "" }
        }
        $AlreadyInPath = $Entries | Where-Object { $_.TrimEnd("\") -ieq $InstallDir.TrimEnd("\") }
        if (-not $AlreadyInPath) {
            $NewPath = ($Entries + $InstallDir) -join ";"
            [Environment]::SetEnvironmentVariable("Path", $NewPath, "User")
            Write-Host "Added $InstallDir to User PATH. Restart your terminal to pick up PATH changes."
        }
    }

    Write-Host "Installed matlab-shell successfully!"
    Write-Host "Program directory: $InstallDir"
    Write-Host "Data directory:    $HOME\.matlab-shell"
    Write-Host ('Run: msh (or & "{0}" --version / --paths)' -f $MshExe)
} finally {
    if (Test-Path -LiteralPath $TempDir) {
        Remove-Item -LiteralPath $TempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
