<#
.SYNOPSIS
    Permanently delete a MyOBE account and the personal data tied to it.

.DESCRIPTION
    Removes a user from users.json and scrubs every other place on disk that
    holds personal data for that person:

      users.json         the account record (password hash, email, tokens,
                         college_type, branch, institution, processed_orders)
      reset_tokens.json  any outstanding password-reset tokens
      invites.json       any roster invite addressed to that email, or
                         accepted by that username
      institutions.json  the username's entry in its institution usage map

    Timestamped backups of every file touched are written next to it unless
    -NoBackup is given. Nothing is deleted until you confirm (or pass -Force).

    NOT touched, on purpose:
      - Cashfree payment records. Those live at the payment provider and are
        financial records you are required to keep; the copy of the order ids
        inside the user record IS removed.
      - sent_log.csv (the bulk-mail send log). Remove the address from it by
        hand if the person should also come off that list.
      - In-memory session data (_store in app.py). It is per-session, never
        written to disk, and goes away on the next restart.

.EXAMPLE
    .\delete-user.ps1 -Email someone@example.com -WhatIf
    (dry run - reports what would go, changes nothing)

.EXAMPLE
    .\delete-user.ps1 -Email someone@example.com
    (shows the plan, then asks you to type the username to confirm)

.EXAMPLE
    .\delete-user.ps1 -Username CSHOD -Force
#>
[CmdletBinding(DefaultParameterSetName = 'ByUsername')]
param(
    [Parameter(ParameterSetName = 'ByUsername', Mandatory = $true, Position = 0)]
    [string] $Username,

    [Parameter(ParameterSetName = 'ByEmail', Mandatory = $true)]
    [string] $Email,

    [string] $DataDir,
    [switch] $Force,
    [switch] $WhatIf,
    [switch] $NoBackup
)

$ErrorActionPreference = 'Stop'

# ---- locate the data directory ----------------------------------------------
if (-not $DataDir) {
    if ($env:DATA_DIR) { $DataDir = $env:DATA_DIR } else { $DataDir = $PSScriptRoot }
}
if (-not (Test-Path $DataDir)) {
    throw "Data directory not found: $DataDir  (pass -DataDir or set DATA_DIR)"
}
$DataDir = (Resolve-Path $DataDir).Path

$usersFile = Join-Path $DataDir 'users.json'
$tokenFile = Join-Path $DataDir 'reset_tokens.json'
$instFile  = Join-Path $DataDir 'institutions.json'
$inviFile  = Join-Path $DataDir 'invites.json'

if (-not (Test-Path $usersFile)) {
    throw "users.json not found at: $usersFile  (pass -DataDir or set DATA_DIR)"
}

function Read-JsonFile([string] $Path) {
    if (-not (Test-Path $Path)) { return $null }
    $raw = Get-Content -Path $Path -Raw -Encoding UTF8
    if ([string]::IsNullOrWhiteSpace($raw)) { return $null }
    return ($raw | ConvertFrom-Json)
}

function Write-JsonFile([string] $Path, $Object) {
    $json = $Object | ConvertTo-Json -Depth 10
    # UTF-8 with NO BOM - app.py opens these with encoding="utf-8"
    [IO.File]::WriteAllText($Path, $json, (New-Object Text.UTF8Encoding($false)))
}

function Backup-File([string] $Path) {
    if ($NoBackup -or $WhatIf) { return }
    $bak = "$Path.bak-" + (Get-Date -Format 'yyyyMMdd-HHmmss')
    Copy-Item -Path $Path -Destination $bak
    Write-Output "  backup: $bak"
}

$users = Read-JsonFile $usersFile
if (-not $users) { throw "users.json is empty or unreadable: $usersFile" }

# ---- find the account --------------------------------------------------------
if ($PSCmdlet.ParameterSetName -eq 'ByEmail') {
    $hits = @($users.PSObject.Properties | Where-Object {
        ($_.Value -isnot [string]) -and $_.Value.email -and ($_.Value.email -ieq $Email)
    })
    if ($hits.Count -eq 0) {
        throw "No account found with email '$Email' in $usersFile"
    }
    if ($hits.Count -gt 1) {
        $names = ($hits | ForEach-Object { $_.Name } | Sort-Object) -join ', '
        throw "Email '$Email' matches more than one account: $names. Re-run with -Username."
    }
    $account = $hits[0]
} else {
    $account = $users.PSObject.Properties |
               Where-Object { $_.Name -ieq $Username } | Select-Object -First 1
    if (-not $account) {
        throw "User '$Username' not found in $usersFile"
    }
}

$realName  = $account.Name
$record    = $account.Value
$userEmail = ''
$instSlug  = ''
if ($record -isnot [string]) {
    $userEmail = [string] $record.email
    $instSlug  = [string] $record.institution
}

# ---- gather everything that will go -----------------------------------------
$plan = New-Object System.Collections.Generic.List[string]
$label = "users.json         remove account '$realName'"
if ($userEmail) { $label = $label + " ($userEmail)" }
$plan.Add($label)

$tokens    = Read-JsonFile $tokenFile
$deadToken = @()
if ($tokens) {
    $deadToken = @($tokens.PSObject.Properties | Where-Object {
        ($_.Value -isnot [string]) -and $_.Value.username -and ($_.Value.username -ieq $realName)
    } | ForEach-Object { $_.Name })
    if ($deadToken.Count -gt 0) {
        $plan.Add("reset_tokens.json  remove $($deadToken.Count) password-reset token(s)")
    }
}

$invites  = Read-JsonFile $inviFile
$deadInvi = @()
if ($invites) {
    $deadInvi = @($invites.PSObject.Properties | Where-Object {
        $v = $_.Value
        if ($v -is [string]) {
            $false
        } else {
            ($userEmail -and $v.email -and ($v.email -ieq $userEmail)) -or
            ($v.accepted_username -and ($v.accepted_username -ieq $realName))
        }
    } | ForEach-Object { $_.Name })
    if ($deadInvi.Count -gt 0) {
        $plan.Add("invites.json       remove $($deadInvi.Count) invite record(s)")
    }
}

$insts       = Read-JsonFile $instFile
$instTouched = $false
if ($insts -and $instSlug) {
    $i = $insts.PSObject.Properties |
         Where-Object { $_.Name -ieq $instSlug } | Select-Object -First 1
    if ($i -and $i.Value.usage -and
        ($i.Value.usage.PSObject.Properties.Name -contains $realName)) {
        $used = $i.Value.usage.$realName
        $plan.Add("institutions.json  remove usage entry '$realName' ($used) from '$($i.Name)'")
        $instTouched = $true
    }
}

Write-Output ''
Write-Output "Data directory: $DataDir"
Write-Output 'About to permanently delete:'
Write-Output ('-' * 70)
foreach ($line in $plan) { Write-Output "  $line" }
Write-Output ('-' * 70)
Write-Output 'This cannot be undone (other than from the backup files).'
Write-Output ''

if ($WhatIf) {
    Write-Output 'Dry run (-WhatIf): nothing was changed.'
    return
}

if (-not $Force) {
    $answer = Read-Host "Type the username '$realName' to confirm deletion"
    if ($answer -cne $realName) {
        Write-Output 'Confirmation did not match. Nothing was deleted.'
        return
    }
}

# ---- delete ------------------------------------------------------------------
Backup-File $usersFile
$users.PSObject.Properties.Remove($realName)
Write-JsonFile $usersFile $users
Write-Output "Deleted account '$realName' from users.json"

if ($deadToken.Count -gt 0) {
    Backup-File $tokenFile
    foreach ($t in $deadToken) { $tokens.PSObject.Properties.Remove($t) }
    Write-JsonFile $tokenFile $tokens
    Write-Output "Removed $($deadToken.Count) reset token(s) from reset_tokens.json"
}

if ($deadInvi.Count -gt 0) {
    Backup-File $inviFile
    foreach ($t in $deadInvi) { $invites.PSObject.Properties.Remove($t) }
    Write-JsonFile $inviFile $invites
    Write-Output "Removed $($deadInvi.Count) invite record(s) from invites.json"
}

if ($instTouched) {
    Backup-File $instFile
    $i = $insts.PSObject.Properties |
         Where-Object { $_.Name -ieq $instSlug } | Select-Object -First 1
    $i.Value.usage.PSObject.Properties.Remove($realName)
    Write-JsonFile $instFile $insts
    Write-Output "Removed usage entry '$realName' from institutions.json"
}

Write-Output ''
Write-Output 'Done. The account is gone immediately - no restart needed.'
if (-not $NoBackup) {
    Write-Output 'Delete the .bak- files once you are satisfied, or the personal data'
    Write-Output 'still exists on disk inside them.'
}
