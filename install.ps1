<#
.SYNOPSIS
  Install SuperCAD 5-skill suite into a local Agent skills directory with atomic rollback.
.DESCRIPTION
  Stages skills/super-cad* into a sibling temporary directory, preserves any existing
  user custom titleblocks under super-cad-residential/assets/templates/user/, validates
  the staged bundle via cad_pack.py before swapping into TargetDir, and rolls back
  automatically if any swap step fails.
.EXAMPLE
  .\install.ps1
  .\install.ps1 -TargetDir "$env:USERPROFILE\.codex\skills" -TitleblockDwg "D:\Standards\titleblock.dwg" -Force
#>
[CmdletBinding()]
param(
    [string]$TargetDir = (Join-Path $env:USERPROFILE ".codex\skills"),
    [string]$TitleblockDwg = "",
    [string]$TitleblockSpec = "",
    [string]$FrameLayer = "",
    [string]$StampName = "",
    [string]$StampLayer = "",
    [switch]$Force,
    [switch]$SkipVerify
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$SourceSkillsRoot = Join-Path $RepoRoot "skills"
$SkillNames = @(
    "super-cad",
    "super-cad-preflight",
    "super-cad-residential",
    "super-cad-review",
    "super-cad-compare"
)

if (-not (Test-Path -LiteralPath $SourceSkillsRoot -PathType Container)) {
    throw "Cannot find skills directory at: $SourceSkillsRoot"
}

foreach ($Name in $SkillNames) {
    $Src = Join-Path $SourceSkillsRoot $Name
    if (-not (Test-Path -LiteralPath $Src -PathType Container)) {
        throw "Missing skill folder in release package: $Src"
    }
}

$PythonCmd = Get-Command python -ErrorAction SilentlyContinue
if ($TitleblockDwg -and -not $PythonCmd) {
    Write-Error "Python 3.10+ is required when -TitleblockDwg is specified. Aborting before modifying target directory."
    exit 2
}

New-Item -ItemType Directory -Path $TargetDir -Force | Out-Null

$ExistingDirs = @()
foreach ($Name in $SkillNames) {
    $Dst = Join-Path $TargetDir $Name
    if (Test-Path -LiteralPath $Dst) {
        $ExistingDirs += $Dst
    }
}
if ($ExistingDirs.Count -gt 0 -and -not $Force) {
    Write-Error ("Target skill directories already exist. Re-run with -Force to upgrade (your custom titleblocks under super-cad-residential\assets\templates\user\ will be preserved):`n  " + ($ExistingDirs -join "`n  "))
    exit 1
}

$RunId = [System.Guid]::NewGuid().ToString("N")
$StageDir = Join-Path $TargetDir (".supercad_stage_" + $RunId)
$BackupDir = Join-Path $TargetDir (".supercad_backup_" + $RunId)
$MovedExisting = @()
$MovedNew = @()

try {
    New-Item -ItemType Directory -Path $StageDir -Force | Out-Null

    # 1. Stage all 5 skills into sibling temporary directory first (atomic-safe)
    foreach ($Name in $SkillNames) {
        Copy-Item -LiteralPath (Join-Path $SourceSkillsRoot $Name) -Destination (Join-Path $StageDir $Name) -Recurse -Force
    }

    # 2. Preserve existing user custom titleblocks/samples inside the staged copy
    $TargetResUserDir = Join-Path $TargetDir "super-cad-residential\assets\templates\user"
    $StagedResUserDir = Join-Path $StageDir "super-cad-residential\assets\templates\user"
    if (Test-Path -LiteralPath $TargetResUserDir -PathType Container) {
        $ExistingUserFiles = Get-ChildItem -LiteralPath $TargetResUserDir -Force | Where-Object { $_.Name -ne ".gitignore" }
        if ($ExistingUserFiles.Count -gt 0) {
            New-Item -ItemType Directory -Path $StagedResUserDir -Force | Out-Null
            foreach ($Item in $ExistingUserFiles) {
                Copy-Item -LiteralPath $Item.FullName -Destination (Join-Path $StagedResUserDir $Item.Name) -Recurse -Force
            }
            Write-Host "[INFO] Preserved $($ExistingUserFiles.Count) existing custom titleblock/sample item(s) into staging."
        }
    }

    # 3. Validate staged bundle BEFORE touching live target directories
    if ($PythonCmd) {
        $StagedPackScript = Join-Path $StageDir "super-cad\scripts\cad_pack.py"
        Write-Host "[INFO] Validating staged SuperCAD bundle before swap..."
        & python -B -X utf8 $StagedPackScript --root $StageDir
        if ($LASTEXITCODE -ne 0) {
            throw "Staged cad_pack.py validation failed with exit code $LASTEXITCODE. Existing installation left untouched."
        }

        if ($TitleblockDwg) {
            $StagedSetupScript = Join-Path $StageDir "super-cad-residential\scripts\setup_titleblock.py"
            $PyArgs = @("-B", "-X", "utf8", $StagedSetupScript, "--dwg", $TitleblockDwg)
            if ($TitleblockSpec) { $PyArgs += @("--spec", $TitleblockSpec) }
            if ($FrameLayer)     { $PyArgs += @("--frame-layer", $FrameLayer) }
            if ($StampName)      { $PyArgs += @("--stamp-name", $StampName) }
            if ($StampLayer)     { $PyArgs += @("--stamp-layer", $StampLayer) }
            Write-Host "[INFO] Registering user titleblock DWG in staging..."
            & python @PyArgs
            if ($LASTEXITCODE -ne 0) {
                throw "setup_titleblock.py failed with exit code $LASTEXITCODE. Existing installation left untouched."
            }
        }
    }

    # 4. Swap staged directories into TargetDir with rollback protection
    if ($ExistingDirs.Count -gt 0) {
        New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
    }
    try {
        foreach ($Name in $SkillNames) {
            $Dst = Join-Path $TargetDir $Name
            if (Test-Path -LiteralPath $Dst) {
                Move-Item -LiteralPath $Dst -Destination (Join-Path $BackupDir $Name) -Force
                $MovedExisting += $Name
            }
            Move-Item -LiteralPath (Join-Path $StageDir $Name) -Destination $Dst -Force
            $MovedNew += $Name
            Write-Host "[OK] Installed $Name -> $Dst"
        }
    } catch {
        Write-Warning "Swap failed ($($_.Exception.Message)). Rolling back previous installation..."
        foreach ($Name in $MovedNew) {
            $Dst = Join-Path $TargetDir $Name
            if (Test-Path -LiteralPath $Dst) {
                Remove-Item -LiteralPath $Dst -Recurse -Force -ErrorAction SilentlyContinue
            }
        }
        foreach ($Name in $MovedExisting) {
            $Bak = Join-Path $BackupDir $Name
            if (Test-Path -LiteralPath $Bak) {
                Move-Item -LiteralPath $Bak -Destination (Join-Path $TargetDir $Name) -Force -ErrorAction SilentlyContinue
            }
        }
        throw
    }

    # 5. Final verification on installed TargetDir
    if (-not $PythonCmd) {
        if ($SkipVerify) {
            Write-Warning "[INSTALLED_UNVERIFIED] Python not found on PATH; skipped cad_pack.py validation due to -SkipVerify."
            exit 0
        }
        Write-Error "[INSTALLED_UNVERIFIED] Skills copied to $TargetDir, but Python 3.10+ was not found on PATH so cad_pack.py verification could not run. Install Python and run cad_pack.py, or re-run with -SkipVerify to acknowledge."
        exit 2
    }

    $PackScript = Join-Path $TargetDir "super-cad\scripts\cad_pack.py"
    Write-Host "[INFO] Running final SuperCAD integrity validation..."
    & python -B -X utf8 $PackScript --root $TargetDir
    if ($LASTEXITCODE -ne 0) {
        throw "Final cad_pack.py validation failed with exit code $LASTEXITCODE"
    }

    Write-Host ""
    Write-Host "SuperCAD installed and verified successfully at: $TargetDir"
    if (-not $TitleblockDwg) {
        Write-Host "Note: Using built-in ISO paper sizes (or preserved custom titleblock). To bind a titleblock DWG later, see:"
        Write-Host "  $(Join-Path $TargetDir 'super-cad-residential\assets\templates\README.md')"
    }
} finally {
    if (Test-Path -LiteralPath $StageDir) {
        Remove-Item -LiteralPath $StageDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path -LiteralPath $BackupDir) {
        Remove-Item -LiteralPath $BackupDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
