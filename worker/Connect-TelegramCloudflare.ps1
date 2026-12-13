[CmdletBinding()]
param(
    [switch]$EnableSchedule
)

$ErrorActionPreference = 'Stop'
$workerDir = $PSScriptRoot
$repoDir = Split-Path -Parent $workerDir
$localConfig = Join-Path $workerDir 'wrangler.local.toml'
$namespaceTitle = 'MACO_FX_WATCHES'
$workerName = 'maco-fx-bot'
$appUrl = 'https://kavalkala-bit.github.io/MACO-FX/'
$webhookSecret = $null
$botToken = $null

function Stop-WithMessage([string]$Message) {
    throw $Message
}

function Invoke-Wrangler([string[]]$Arguments) {
    Push-Location -LiteralPath $workerDir
    try {
        $output = & npx.cmd --yes wrangler@latest @Arguments 2>&1
        if ($LASTEXITCODE -ne 0) {
            Stop-WithMessage "Wrangler failed during '$($Arguments[0])'. Review the sanitized CLI output above; no secrets are printed by this script."
        }
        return ($output -join [Environment]::NewLine)
    }
    finally { Pop-Location }
}

function Set-WranglerSecret([string]$Name, [string]$Value) {
    # Wrangler supports reading the secret from stdin. It never appears in CLI arguments or shell history.
    Push-Location -LiteralPath $workerDir
    try {
        $output = $Value | & npx.cmd --yes wrangler@latest secret put $Name --config $localConfig 2>&1
        if ($LASTEXITCODE -ne 0) {
            Stop-WithMessage "Could not store secret $Name with Wrangler. The value was not printed."
        }
    }
    finally { Pop-Location }
}

function ConvertFrom-SecurePrompt([string]$Prompt) {
    $secure = Read-Host -Prompt $Prompt -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}

function Invoke-Telegram([string]$Method, [hashtable]$Body = @{}) {
    $uri = "https://api.telegram.org/bot$botToken/$Method"
    try {
        return Invoke-RestMethod -Method Post -Uri $uri -Body $Body -TimeoutSec 30
    }
    catch {
        # Do not re-emit the exception because its request URI contains the bot token.
        Stop-WithMessage "Telegram method '$Method' failed. Verify the token and network, then rerun this script. The request URI was suppressed."
    }
}

Write-Host 'MACO FX Telegram + Cloudflare Workers Free setup' -ForegroundColor Cyan
Write-Host 'This creates/updates a local ignored config and does not touch tracked worker/wrangler.toml.'
Write-Host 'It does not configure paid products. Confirm the Cloudflare account is on Workers Free.'
$freeConfirm = Read-Host 'Type FREE to confirm Workers Free and no paid Workers plan'
if ($freeConfirm -cne 'FREE') { Stop-WithMessage 'Stopped before changing Cloudflare resources.' }

if (-not (Get-Command npx.cmd -ErrorAction SilentlyContinue)) { Stop-WithMessage 'Node.js/npm (npx.cmd) is required.' }
$ignored = git -C $repoDir check-ignore 'worker/wrangler.local.toml'
if (-not $ignored) { Stop-WithMessage 'worker/wrangler.local.toml is not ignored by Git; stop before writing local configuration.' }

$who = & npx.cmd --yes wrangler@latest whoami 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Wrangler is not authorized to Cloudflare. The next command opens Cloudflare login; this is not GitHub authorization.'
    & npx.cmd --yes wrangler@latest login | Out-Host
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'Cloudflare login was not completed.' }
    $who = & npx.cmd --yes wrangler@latest whoami 2>&1
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'Cloudflare authorization is still unavailable.' }
}
Write-Host ($who -join [Environment]::NewLine)

$botToken = ConvertFrom-SecurePrompt 'Enter Telegram BotFather token (hidden input; never paste it into chat)'
if ($botToken -notmatch '^\d+:[A-Za-z0-9_-]{20,}$') { Stop-WithMessage 'Token format did not look like a Telegram bot token.' }
$me = Invoke-Telegram 'getMe'
if (-not $me.ok -or -not $me.result.username) { Stop-WithMessage 'Telegram getMe did not return a bot username.' }
$botUsername = $me.result.username
Write-Host "Telegram bot verified: @$botUsername"

$oldHook = Invoke-Telegram 'getWebhookInfo'
if ($oldHook.result.url) {
    Write-Host "A webhook is already configured: $($oldHook.result.url)"
    $replace = Read-Host 'Type REPLACE to migrate this bot webhook to the new Worker, or press Enter to stop'
    if ($replace -cne 'REPLACE') { Stop-WithMessage 'Stopped; existing webhook was left unchanged.' }
    $removed = Invoke-Telegram 'deleteWebhook' @{ drop_pending_updates = $false }
    if (-not $removed.ok) { Stop-WithMessage 'Could not clear the prior webhook; stopped before deployment.' }
}

Write-Host 'Send /start to this bot in a private Telegram chat, then press Enter here.'
[void](Read-Host 'Press Enter after sending /start')
$updates = Invoke-Telegram 'getUpdates' @{ limit = 100; allowed_updates = '["message"]' }
$privateChats = @($updates.result | Where-Object { $_.message.chat.type -eq 'private' } | ForEach-Object {
    [pscustomobject]@{ id = [string]$_.message.chat.id; username = [string]$_.message.from.username }
} | Sort-Object id -Unique)
if (-not $privateChats.Count) { Stop-WithMessage 'No private chat found. Send /start to the bot and rerun the script.' }
Write-Host 'Private chat IDs found (message text is not displayed):'
$privateChats | Format-Table -AutoSize | Out-Host
$chatIds = (Read-Host 'Enter allowed private chat IDs separated by commas (maximum 20)').Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ }
if (-not $chatIds.Count -or $chatIds.Count -gt 20 -or @($chatIds | Where-Object { $_ -notmatch '^-?\d+$' }).Count) {
    Stop-WithMessage 'Choose 1–20 numeric private chat IDs.'
}
if (@($chatIds | Select-Object -Unique).Count -ne $chatIds.Count) { Stop-WithMessage 'Duplicate chat IDs are not allowed.' }
foreach ($id in $chatIds) {
    if ($privateChats.id -notcontains $id) { Stop-WithMessage "Chat ID $id was not in the private getUpdates results; stopped." }
}

$namespaceId = $null
if (Test-Path -LiteralPath $localConfig) {
    $configText = Get-Content -LiteralPath $localConfig -Raw
    if ($configText -notmatch '(?m)^id\s*=\s*"([a-fA-F0-9-]{16,})"\s*$') {
        Stop-WithMessage 'Existing wrangler.local.toml has no valid KV namespace ID; inspect it manually. It was not overwritten.'
    }
    $namespaceId = $Matches[1]
    Write-Host "Reusing the KV namespace recorded in ignored local config ($namespaceId)."
}
else {
    $create = Invoke-Wrangler @('kv','namespace','create',$namespaceTitle)
    if ($create -notmatch '(?im)\bid\b\s*[:=]\s*"?([a-f0-9-]{16,})') {
        Stop-WithMessage 'Namespace creation returned no recognizable ID. Check Cloudflare dashboard before rerunning to avoid creating a duplicate.'
    }
    $namespaceId = $Matches[1]
}

$config = @"
name = "$workerName"
main = "index.mjs"
compatibility_date = "2026-12-13"

[vars]
FX_APP_URL = "$appUrl"
BOT_USERNAME = "$botUsername"

[[kv_namespaces]]
binding = "FX_KV"
id = "$namespaceId"
"@
[IO.File]::WriteAllText($localConfig, $config, [Text.UTF8Encoding]::new($false))
if (-not (git -C $repoDir check-ignore 'worker/wrangler.local.toml')) { Remove-Item -LiteralPath $localConfig -Force; Stop-WithMessage 'Git did not ignore local config; removed it and stopped.' }

Write-Host 'Deploying the Worker without a cron trigger; notifications remain unscheduled.'
$deploy = Invoke-Wrangler @('deploy','--config',$localConfig)
Write-Host $deploy
if ($deploy -notmatch '(?im)(https://[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev(?:/[^\s]*)?)') {
    Stop-WithMessage 'Could not find the Worker HTTPS URL in Wrangler deploy output. Copy it from Wrangler and rerun the checks manually.'
}
$workerUrl = $Matches[1].TrimEnd('/')

Write-Host 'Wrangler will request secret values through stdin; values are not command-line arguments.'
Set-WranglerSecret 'TELEGRAM_BOT_TOKEN' $botToken
$botToken = $null
$secretBytes = [byte[]]::new(48)
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
try { $rng.GetBytes($secretBytes) } finally { $rng.Dispose() }
$webhookSecret = [Convert]::ToBase64String($secretBytes).TrimEnd('=').Replace('+','-').Replace('/','_')
[Array]::Clear($secretBytes, 0, $secretBytes.Length)
Set-WranglerSecret 'WEBHOOK_SECRET' $webhookSecret
Set-WranglerSecret 'FX_ALLOWED_CHAT_IDS' ($chatIds -join ',')

foreach ($route in @('openapi','agent-openapi','calculation/schema','snapshot','geography','commercial-quotes','commercial-log','discovery','observations/schema','catalog-proposals/schema')) {
    try {
        $payload = Invoke-RestMethod -Method Get -Uri "$workerUrl/api/v1/$route" -TimeoutSec 20
        if ($null -eq $payload) { throw 'empty response' }
        Write-Host "PASS Worker GET /api/v1/$route"
    } catch { Stop-WithMessage "Worker endpoint /api/v1/$route failed. Notifications were not scheduled." }
}
$calc = @{ amount = 25000; from_currency = 'RUB'; to_currency = 'RSD'; start = 'RU:tver:cash'; end = 'RS:novi-sad:cash' } | ConvertTo-Json -Compress
try {
    $calcResult = Invoke-RestMethod -Method Post -Uri "$workerUrl/api/v1/calculate" -ContentType 'application/json' -Body $calc -TimeoutSec 30
    if ($calcResult.schema -ne 'maco-fx.calculation.v1') { throw 'bad schema' }
    Write-Host "PASS MACO Agent calculation API (results: $(@($calcResult.results).Count)); empty results are valid when no current route is priced."
} catch { Stop-WithMessage 'MACO Agent calculation API check failed. Webhook was not registered and cron remains disabled.' }
try {
    $invalid = Invoke-RestMethod -Method Post -Uri "$workerUrl/api/v1/calculate" -ContentType 'application/json' -Body '{"amount":0}' -TimeoutSec 20
    Stop-WithMessage 'MACO Agent API accepted an invalid request; webhook was not registered.'
} catch {
    if ($_.Exception.Response.StatusCode.value__ -ne 400) { Stop-WithMessage 'MACO Agent API invalid-request rejection did not return HTTP 400.' }
    Write-Host 'PASS MACO Agent rejects invalid calculation input (HTTP 400)'
}
try {
    $null = Invoke-WebRequest -Method Post -Uri "$workerUrl/telegram" -ContentType 'application/json' -Body '{}' -TimeoutSec 20
    Stop-WithMessage 'Telegram webhook accepted a request without its secret header.'
} catch {
    if ($_.Exception.Response.StatusCode.value__ -ne 403) { Stop-WithMessage 'Webhook secret guard did not return HTTP 403 for an unauthenticated request.' }
    Write-Host 'PASS webhook rejects requests without Telegram secret header (HTTP 403)'
}

$commands = @(
    @{ command='fx'; description='Open MACO FX' }, @{ command='help'; description='Show commands' },
    @{ command='status'; description='Show data freshness' }, @{ command='rate'; description='Calculate a route' },
    @{ command='watch'; description='Manage route observations' }
) | ConvertTo-Json -Compress
$null = Invoke-Telegram 'setMyCommands' @{ commands = $commands }
$hookUrl = "$workerUrl/telegram"
$hook = Invoke-Telegram 'setWebhook' @{ url=$hookUrl; secret_token=$webhookSecret; allowed_updates='["message"]'; max_connections=5; drop_pending_updates=$false }
if (-not $hook.ok) { Stop-WithMessage 'Telegram rejected setWebhook. Worker is deployed but no notifications schedule was enabled.' }
$webhookSecret = $null
$hookCheck = Invoke-Telegram 'getWebhookInfo'
if ($hookCheck.result.url -ne $hookUrl) { Stop-WithMessage 'Webhook URL verification did not match the deployed Worker.' }
Write-Host "PASS Telegram webhook -> $hookUrl"

if ($EnableSchedule) {
    Write-Host 'Before enabling the six-hour schedule, test in Telegram private chat: /start, /help, /watch add 10000 RUB RSD RU:tver:cash RS:novi-sad:cash, /watch list, /watch pause ID, /watch resume ID, /watch target ID 0.005, /watch remove ID.'
    $accepted = Read-Host 'After those command checks pass, type COMMANDS-PASS to enable scheduled notifications'
    if ($accepted -cne 'COMMANDS-PASS') { Stop-WithMessage 'Worker is deployed and webhook active; schedule remains disabled.' }
    Add-Content -LiteralPath $localConfig -Value "`n[triggers]`ncrons = [`"17 */6 * * *`"]"
    $deploy = Invoke-Wrangler @('deploy','--config',$localConfig)
    Write-Host $deploy
    Write-Host 'Scheduled notifications enabled at 00:17, 06:17, 12:17, and 18:17 UTC.'
} else {
    Write-Host 'Schedule remains disabled. After manually testing Telegram commands, rerun with -EnableSchedule to opt in.' -ForegroundColor Yellow
}

Write-Host "Worker URL: $workerUrl"
Write-Host 'Local configuration: worker/wrangler.local.toml (Git-ignored). No paid product was selected.'
