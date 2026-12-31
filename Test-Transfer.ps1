# Build an offline change ticket and prove the inverse edits restore the model.
[CmdletBinding()]
param(
    [string]$CasePath = (Join-Path $PSScriptRoot 'transfer.json'),
    [string]$Proposal = 'transfer'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$engine = Join-Path $PSScriptRoot 'review.py'

function Read-Review([string]$FileName) {
    $raw = & python $engine $FileName --json
    if ($LASTEXITCODE -ne 0) { throw 'Case validation failed' }
    return ($raw -join [Environment]::NewLine | ConvertFrom-Json -AsHashtable)
}

function Format-Edits($Edits) {
    foreach ($pair in $Edits.remove) { "- Remove $($pair[0]) from $($pair[1])" }
    foreach ($pair in $Edits.add) { "- Add $($pair[0]) to $($pair[1])" }
}

$review = Read-Review $CasePath
if (-not $review.proposals.Contains($Proposal)) { throw 'Unknown proposal' }
$plan = $review.proposals[$Proposal]
if (-not $plan.matches) {
    foreach ($item in $plan.findings) { Write-Warning "$($item.user) $($item.type) $($item.right)" }
    exit 1
}

$model = Get-Content -LiteralPath $CasePath -Raw -Encoding utf8 | ConvertFrom-Json -AsHashtable
foreach ($action in 'remove', 'add') {
    foreach ($pair in $plan.edits[$action]) {
        $subject, $group = $pair
        $table = if ($model.users.Contains($subject)) { $model.users } else { $model.groups }
        if ($action -eq 'remove') {
            $table[$subject] = @($table[$subject] | Where-Object { $_ -cne $group })
        } else {
            $table[$subject] = @($table[$subject]) + @($group)
        }
    }
}

$undo = @{ remove = $plan.edits.add; add = $plan.edits.remove }
$model.proposals = @{ rollback = $undo }
$temp = [System.IO.Path]::GetTempFileName()
try {
    $model | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $temp -Encoding utf8
    $check = Read-Review $temp
    $initial = $review.before.access | ConvertTo-Json -Depth 20 -Compress
    $restored = $check.proposals.rollback.access | ConvertTo-Json -Depth 20 -Compress
    if ($check.before.findings.Count -ne 0 -or $initial -cne $restored) {
        throw 'Forward or rollback check failed'
    }
} finally {
    Remove-Item -LiteralPath $temp
}

"## $($review.ticket) / $Proposal"
""
"### Proposed membership edits"
Format-Edits $plan.edits
""
"### Rollback in the lab"
Format-Edits $undo
""
"Rollback verified against all original permission paths reported by the model."
"Rollback also restores the original exception. Reopen the ticket if used."
