[CmdletBinding()]
param([switch]$EnableSchedule)

$ErrorActionPreference = 'Stop'
$workerDir = $PSScriptRoot
$configPath = Join-Path $workerDir 'wrangler.local.toml'
Import-Module (Join-Path $workerDir 'TelegramCloudflare.Setup.psm1') -Force

function ConvertTo-PlainText([Security.SecureString]$Value) {
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Value)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}

function Invoke-LocalTelegram([string]$Method, [hashtable]$Body, [string]$Token) {
    $uri = "https://api.telegram.org/bot$Token/$Method"
    try { return Invoke-RestMethod -Method Post -Uri $uri -Body $Body -TimeoutSec 30 }
    catch { throw "Telegram method '$Method' failed. Request URL and token are suppressed." }
    finally { $uri = $null; $Token = $null; $Body = $null }
}

function Invoke-LocalHttpCheck([string]$Uri, [string]$Kind) {
    try {
        switch ($Kind) {
            'GET' { $data = Invoke-RestMethod -Method Get -Uri $Uri -TimeoutSec 20; if ($null -eq $data) { throw 'empty JSON response' } }
            'POST_VALID' {
                $body = @{ amount=25000; from_currency='RUB'; to_currency='RSD'; start='RU:tver:cash'; end='RS:novi-sad:cash' } | ConvertTo-Json -Compress
                $data = Invoke-RestMethod -Method Post -Uri $Uri -ContentType 'application/json' -Body $body -TimeoutSec 30
                if ($data.schema -ne 'maco-fx.calculation.v1') { throw 'calculation schema mismatch' }
            }
            'POST_INVALID_400' {
                try { $null = Invoke-RestMethod -Method Post -Uri $Uri -ContentType 'application/json' -Body '{"amount":0}' -TimeoutSec 20; throw 'invalid input was accepted' }
                catch { if ($_.Exception.Response.StatusCode.value__ -ne 400) { throw 'invalid input did not return HTTP 400' } }
            }
            'POST_NO_SECRET_403' {
                try { $null = Invoke-WebRequest -Method Post -Uri $Uri -ContentType 'application/json' -Body '{}' -TimeoutSec 20; throw 'unauthenticated webhook was accepted' }
                catch { if ($_.Exception.Response.StatusCode.value__ -ne 403) { throw 'webhook guard did not return HTTP 403' } }
            }
        }
    } catch { throw "Smoke check $Kind failed for $Uri." }
}

$adapters = @{}
$adapters.Wrangler = {
    param([string[]]$Arguments, [string]$SecretValue)
    Push-Location -LiteralPath $workerDir
    try {
        if ($null -ne $SecretValue) { $output = $SecretValue | & npx.cmd @Arguments 2>&1 }
        else { $output = & npx.cmd @Arguments 2>&1 }
        if ($LASTEXITCODE -ne 0) { throw "Wrangler command '$($Arguments[2])' failed; output suppressed." }
        return ($output -join [Environment]::NewLine)
    } finally { Pop-Location; $SecretValue = $null; $output = $null }
}
$adapters.Telegram = { param($Method,$Body,$Token) Invoke-LocalTelegram $Method $Body $Token }
$adapters.GetToken = {
    $secure = Read-Host 'Telegram BotFather token (hidden input; do not paste it into chat)' -AsSecureString
    try { ConvertTo-PlainText $secure }
    finally { if ($secure) { $secure.Dispose() }; $secure = $null }
}
$adapters.GetChatIds = {
    param($Updates,$ExistingHook)
    if ($Updates) {
        $chats = @($Updates.result | Where-Object { $_.message.chat.type -eq 'private' } | ForEach-Object { [pscustomobject]@{ id=[string]$_.message.chat.id; username=[string]$_.message.from.username } } | Sort-Object id -Unique)
        if (-not $chats.Count) { throw 'No private chat found. Send /start to the bot and rerun setup.' }
        Write-Host 'Private chat IDs (message content is not displayed):'
        $chats | Format-Table -AutoSize | Out-Host
    } else { Write-Host 'A webhook is already active, so getUpdates is unavailable. Enter an already known private chat ID.' }
    return (Read-Host 'Allowed private chat ID(s), comma separated; maximum 20').Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ }
}
$adapters.ConfirmFree = { Read-Host 'Confirm Cloudflare Workers Free by typing FREE' }
$adapters.ConfirmReplaceHook = { param($Url) Write-Host "Existing webhook: $Url"; Read-Host 'Type REPLACE to move this bot webhook; no deleteWebhook call will be made' }
$adapters.ConfirmSchedule = { Read-Host 'After command acceptance, type COMMANDS-PASS to enable the six-hour schedule' }
$adapters.ReadConfig = { param($Path) if (Test-Path -LiteralPath $Path) { Get-Content -LiteralPath $Path -Raw } else { $null } }
$adapters.WriteConfig = { param($Path,$Text) [IO.File]::WriteAllText($Path,$Text,[Text.UTF8Encoding]::new($false)) }
$adapters.SaveWebhookSecret = {
    param($Path,$Secret)
    $secure = ConvertTo-SecureString -String $Secret -AsPlainText -Force
    try { ConvertFrom-SecureString $secure | Set-Content -LiteralPath $Path -Encoding ASCII }
    finally { $secure.Dispose(); $Secret = $null }
}
$adapters.LoadWebhookSecret = {
    param($Path)
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    $secure = ConvertTo-SecureString (Get-Content -LiteralPath $Path -Raw)
    try { ConvertTo-PlainText $secure }
    finally { $secure.Dispose(); $secure = $null }
}
$adapters.HttpCheck = { param($Uri,$Kind) Invoke-LocalHttpCheck $Uri $Kind; Write-Host "PASS $Kind $Uri" }
$adapters.Info = { param($Message) Write-Host $Message -ForegroundColor Green }

try {
    if (-not $EnableSchedule) {
        $repoDir = Split-Path -Parent $workerDir
        foreach ($ignoredPath in @('worker/wrangler.local.toml','worker/wrangler.local.toml.webhook-secret.dpapi')) {
            if (-not (git -C $repoDir check-ignore $ignoredPath)) { throw "$ignoredPath is not ignored by Git." }
        }
    }
    $mode = if ($EnableSchedule) { 'Schedule' } else { 'Setup' }
    $result = Invoke-MacoTelegramSetup -Mode $mode -ConfigPath $configPath -Adapters $adapters
    Write-Host "Result: $result"
} catch {
    Write-Error $_.Exception.Message
    exit 1
} finally {
    $adapters.GetToken = $null
    $adapters.Telegram = $null
    $adapters.Wrangler = $null
    $adapters = $null
    Remove-Module TelegramCloudflare.Setup -ErrorAction SilentlyContinue
}
