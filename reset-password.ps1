<#
.SYNOPSIS
    Reset the login password for a MyOBE user in users.json.

.DESCRIPTION
    Rewrites only the "password" field of the given user with a fresh
    werkzeug-compatible PBKDF2-SHA256 hash. Every other field (tokens,
    email, college_type, branch, institution ...) is left untouched.
    No Python or werkzeug needed - the hash is computed with .NET.

.EXAMPLE
    .\reset-password.ps1 -Username CSHOD
    (prompts for the new password, hidden)

.EXAMPLE
    .\reset-password.ps1 -Username CSHOD -Password 'NewPass123' -NoBackup

.EXAMPLE
    .\reset-password.ps1 -List
#>
[CmdletBinding(DefaultParameterSetName = 'Reset')]
param(
    [Parameter(ParameterSetName = 'Reset', Mandatory = $true, Position = 0)]
    [string] $Username,

    [Parameter(ParameterSetName = 'Reset')]
    [string] $Password,

    [Parameter(ParameterSetName = 'List')]
    [switch] $List,

    [string] $UsersFile,
    [int]    $Iterations = 600000,
    [switch] $NoBackup
)

$ErrorActionPreference = 'Stop'

# ---- locate users.json -------------------------------------------------------
if (-not $UsersFile) {
    if ($env:DATA_DIR) { $UsersFile = Join-Path $env:DATA_DIR 'users.json' }
    else               { $UsersFile = Join-Path $PSScriptRoot 'users.json' }
}
if (-not (Test-Path $UsersFile)) {
    throw "users.json not found at: $UsersFile  (pass -UsersFile or set DATA_DIR)"
}
$UsersFile = (Resolve-Path $UsersFile).Path

$users = Get-Content -Path $UsersFile -Raw -Encoding UTF8 | ConvertFrom-Json

if ($List) {
    Write-Output ''
    Write-Output "Users in $UsersFile"
    Write-Output ('-' * 60)
    foreach ($p in $users.PSObject.Properties) {
        $email  = ''
        $tokens = ''
        if ($p.Value -isnot [string]) {
            $email  = $p.Value.email
            $tokens = $p.Value.tokens
        }
        Write-Output ("  {0,-20} {1,-30} tokens: {2}" -f $p.Name, $email, $tokens)
    }
    Write-Output ''
    return
}

# ---- find the user (case-insensitive match, exact name preserved) ------------
$match = $users.PSObject.Properties | Where-Object { $_.Name -ieq $Username }
if (-not $match) {
    $known = ($users.PSObject.Properties.Name | Sort-Object) -join ', '
    throw "User '$Username' not found. Known users: $known"
}
$realName = $match.Name

# ---- get the new password ----------------------------------------------------
if (-not $Password) {
    $s1 = Read-Host -Prompt "New password for '$realName'" -AsSecureString
    $s2 = Read-Host -Prompt "Confirm password"             -AsSecureString
    $b1 = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s1)
    $b2 = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s2)
    try {
        $p1 = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b1)
        $p2 = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b2)
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b1)
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b2)
    }
    if ($p1 -ne $p2) { throw "Passwords do not match." }
    $Password = $p1
}
if ($Password.Length -lt 6) {
    throw "Password must be at least 6 characters (the signup form enforces 6)."
}

# ---- build a werkzeug 'pbkdf2:sha256:<iters>$<salt>$<hex>' hash --------------
$alphabet = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
$rng      = [Security.Cryptography.RandomNumberGenerator]::Create()
$rb       = New-Object byte[] 16
$rng.GetBytes($rb)
$salt = -join ($rb | ForEach-Object { $alphabet[$_ % $alphabet.Length] })

$pwBytes   = [Text.Encoding]::UTF8.GetBytes($Password)
$saltBytes = [Text.Encoding]::UTF8.GetBytes($salt)
$kdf = New-Object Security.Cryptography.Rfc2898DeriveBytes(
    $pwBytes, $saltBytes, $Iterations,
    [Security.Cryptography.HashAlgorithmName]::SHA256)
try   { $key = $kdf.GetBytes(32) }
finally { $kdf.Dispose() }

$hex  = ($key | ForEach-Object { $_.ToString('x2') }) -join ''
$hash = 'pbkdf2:sha256:' + $Iterations + '$' + $salt + '$' + $hex

# ---- write it back -----------------------------------------------------------
if ($users.$realName -is [string]) {
    # legacy flat record: app.py migrates these, but keep the shape it expects
    $users.$realName = [pscustomobject]@{
        password     = $hash
        tokens       = 5
        college_type = 'engineering'
    }
} else {
    if ($users.$realName.PSObject.Properties.Name -contains 'password') {
        $users.$realName.password = $hash
    } else {
        $users.$realName | Add-Member -NotePropertyName password -NotePropertyValue $hash
    }
}

if (-not $NoBackup) {
    $bak = "$UsersFile.bak-" + (Get-Date -Format 'yyyyMMdd-HHmmss')
    Copy-Item -Path $UsersFile -Destination $bak
    Write-Output "Backup written: $bak"
}

$out = $users | ConvertTo-Json -Depth 10
# UTF-8 with NO BOM - app.py opens users.json with encoding="utf-8"
[IO.File]::WriteAllText($UsersFile, $out, (New-Object Text.UTF8Encoding($false)))

Write-Output "Password reset for '$realName' in $UsersFile"
Write-Output "They can log in with the new password immediately - no restart needed."
