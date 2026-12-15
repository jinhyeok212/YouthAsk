[CmdletBinding()]
param(
    [ValidateRange(0.01, 168.0)]
    [double]$DurationHours = 8.0,

    [ValidateSet("Both", "Snowflake", "KureV3")]
    [string]$Model = "Both",

    [ValidateRange(0, 3600)]
    [int]$DelaySeconds = 10,

    [string]$PythonPath = ".\.venv\Scripts\python.exe"
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root

# All referenced model revisions are already cached. Avoid a network HEAD request
# on every fresh Python process during long repeat runs.
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:HF_HUB_DISABLE_TELEMETRY = "1"

$python = (Resolve-Path $PythonPath).Path
$workDir = Join-Path $root "experiments\long_repeats"
$configDir = Join-Path $workDir "configs"
$logDir = Join-Path $workDir "logs"
$summaryPath = Join-Path $workDir "summary.csv"
$stopPath = Join-Path $workDir "STOP"
$supervisorLog = Join-Path $workDir "supervisor.log"

New-Item -ItemType Directory -Force -Path $configDir, $logDir | Out-Null

$specs = @{
    Snowflake = @{
        Prefix = "exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120"
        NamePrefix = "full-snowflake-arctic-l-v2-ko-200-fixed-800-ov120"
        Template = "experiments\exp_full_snowflake_arctic_l_v2_ko_200_fixed_800_ov120_v4\experiment_config.yaml"
    }
    KureV3 = @{
        Prefix = "exp_full_kure_v3_200_fixed_800_ov120"
        NamePrefix = "full-kure-v3-200-fixed-800-ov120"
        Template = "experiments\exp_full_kure_v3_200_fixed_800_ov120_v4\experiment_config.yaml"
    }
}

if ($Model -eq "Both") {
    $modelOrder = @("Snowflake", "KureV3")
} else {
    $modelOrder = @($Model)
}

foreach ($modelName in $modelOrder) {
    $templatePath = Join-Path $root $specs[$modelName].Template
    if (-not (Test-Path -LiteralPath $templatePath -PathType Leaf)) {
        throw "Template config not found: $templatePath"
    }
}

function Write-SupervisorLog {
    param([string]$Message)
    $line = "{0} | {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    Add-Content -LiteralPath $supervisorLog -Value $line -Encoding UTF8
}

function Get-NextVersion {
    param([string]$Prefix)
    $pattern = "^{0}_v(?<version>\d+)$" -f [regex]::Escape($Prefix)
    $versions = @()

    Get-ChildItem -LiteralPath (Join-Path $root "experiments") -Directory | ForEach-Object {
        if ($_.Name -match $pattern) {
            $versions += [int]$Matches.version
        }
    }
    Get-ChildItem -LiteralPath $configDir -File -Filter "*.yaml" | ForEach-Object {
        if ($_.BaseName -match $pattern) {
            $versions += [int]$Matches.version
        }
    }

    if ($versions.Count -eq 0) {
        return 1
    }
    return (($versions | Measure-Object -Maximum).Maximum + 1)
}

function New-RunConfig {
    param([string]$ModelName)
    $spec = $specs[$ModelName]
    $version = Get-NextVersion -Prefix $spec.Prefix
    $runId = "{0}_v{1}" -f $spec.Prefix, $version
    $previousId = "{0}_v{1}" -f $spec.Prefix, ($version - 1)
    $experimentName = "{0}-v{1}" -f $spec.NamePrefix, $version
    $templatePath = Join-Path $root $spec.Template
    $configPath = Join-Path $configDir "$runId.yaml"

    $content = Get-Content -Raw -Encoding UTF8 -LiteralPath $templatePath
    $content = $content -replace '(?m)^experiment_id:\s*.*$', "experiment_id: $runId"
    $content = $content -replace '(?m)^experiment_name:\s*.*$', "experiment_name: $experimentName"
    $content = $content -replace '(?m)^base_experiment_id:\s*.*$', "base_experiment_id: $previousId"
    Set-Content -LiteralPath $configPath -Value $content -Encoding UTF8

    return @{
        RunId = $runId
        ConfigPath = $configPath
        Version = $version
    }
}

function Add-SummaryRow {
    param(
        [string]$RunId,
        [string]$ModelName,
        [datetime]$StartedAt,
        [datetime]$FinishedAt,
        [string]$Status,
        [int]$ExitCode,
        [string]$ConfigPath,
        [string]$LogPath
    )
    $row = [pscustomobject]@{
        run_id = $RunId
        model = $ModelName
        started_at = $StartedAt.ToString("o")
        finished_at = $FinishedAt.ToString("o")
        elapsed_seconds = [math]::Round(($FinishedAt - $StartedAt).TotalSeconds, 3)
        status = $Status
        exit_code = $ExitCode
        config_path = $ConfigPath
        log_path = $LogPath
    }
    if (Test-Path -LiteralPath $summaryPath) {
        $row | Export-Csv -LiteralPath $summaryPath -NoTypeInformation -Append -Encoding UTF8
    } else {
        $row | Export-Csv -LiteralPath $summaryPath -NoTypeInformation -Encoding UTF8
    }
}

$started = Get-Date
$deadline = $started.AddHours($DurationHours)
Write-SupervisorLog "START duration_hours=$DurationHours deadline=$($deadline.ToString('o')) models=$($modelOrder -join ',')"

$iteration = 0
while ((Get-Date) -lt $deadline) {
    if (Test-Path -LiteralPath $stopPath) {
        Write-SupervisorLog "STOP marker detected: $stopPath"
        break
    }

    $modelName = $modelOrder[$iteration % $modelOrder.Count]
    $run = New-RunConfig -ModelName $modelName
    $runLog = Join-Path $logDir "$($run.RunId).log"
    $runStarted = Get-Date
    $exitCode = 1
    $status = "FAILED"

    Write-SupervisorLog "RUN_START model=$modelName run_id=$($run.RunId)"
    try {
        $savedErrorActionPreference = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        & $python -m src.experiments.runner --config $run.ConfigPath --validate-only 2>&1 |
            Out-File -FilePath $runLog -Encoding UTF8
        $exitCode = $LASTEXITCODE
        $ErrorActionPreference = $savedErrorActionPreference
        if ($exitCode -ne 0) {
            throw "Validation failed with exit code $exitCode"
        }

        $ErrorActionPreference = "Continue"
        & $python -m src.experiments.runner --config $run.ConfigPath 2>&1 |
            Out-File -FilePath $runLog -Encoding UTF8 -Append
        $exitCode = $LASTEXITCODE
        $ErrorActionPreference = $savedErrorActionPreference
        if ($exitCode -ne 0) {
            throw "Experiment failed with exit code $exitCode"
        }
        $status = "SUCCESS"
    } catch {
        $ErrorActionPreference = "Stop"
        $_ | Out-String | Add-Content -LiteralPath $runLog -Encoding UTF8
        Write-SupervisorLog "RUN_ERROR run_id=$($run.RunId) message=$($_.Exception.Message)"
    }

    $runFinished = Get-Date
    Add-SummaryRow -RunId $run.RunId -ModelName $modelName -StartedAt $runStarted `
        -FinishedAt $runFinished -Status $status -ExitCode $exitCode `
        -ConfigPath $run.ConfigPath -LogPath $runLog
    Write-SupervisorLog "RUN_END run_id=$($run.RunId) status=$status elapsed_seconds=$([math]::Round(($runFinished - $runStarted).TotalSeconds, 3))"

    $iteration += 1
    if ((Get-Date) -lt $deadline -and $DelaySeconds -gt 0) {
        Start-Sleep -Seconds $DelaySeconds
    }
}

Write-SupervisorLog "END completed_runs=$iteration"
