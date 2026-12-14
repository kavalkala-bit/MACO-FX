Set-StrictMode -Version Latest

function New-MacoWebhookSecret {
    $bytes = [byte[]]::new(48)
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    try { return [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+','-').Replace('/','_') }
    finally { [Array]::Clear($bytes, 0, $bytes.Length) }
}

function Invoke-MacoTelegramSetup {
    [CmdletBinding()]
    param(
        [ValidateSet('Setup','Schedule')][string]$Mode,
        [Parameter(Mandatory)][string]$ConfigPath,
        [Parameter(Mandatory)][hashtable]$Adapters,
        [string]$WorkerName = 'maco-fx-bot',
        [string]$AppUrl = 'https://kavalkala-bit.github.io/MACO-FX/'
    )

    foreach ($name in @('Wrangler','Telegram','GetToken','GetChatIds','ConfirmFree','ConfirmReplaceHook','ConfirmSchedule','ReadConfig','WriteConfig','SaveWebhookSecret','LoadWebhookSecret','HttpCheck','Info')) {
        if (-not $Adapters.ContainsKey($name) -or $Adapters[$name] -isnot [scriptblock]) { throw "Missing adapter: $name" }
    }
    function Invoke-Wrangler([string[]]$Arguments, [string]$SecretValue) {
        try { return (& $Adapters.Wrangler $Arguments $SecretValue) }
        finally { $SecretValue = $null }
    }
    function Invoke-Telegram([string]$Method, [hashtable]$Body, [string]$Token) {
        try { $result = & $Adapters.Telegram $Method $Body $Token }
        catch { throw "Telegram method '$Method' failed; request details were suppressed." }
        if (-not $result.ok) { throw "Telegram method '$Method' returned an unsuccessful result." }
        return $result
    }
    function Read-ConfigText { return (& $Adapters.ReadConfig $ConfigPath) }
    function Write-ConfigText([string]$Text) { & $Adapters.WriteConfig $ConfigPath $Text }

    $token = $null
    $webhookSecret = $null
    try {
        $config = Read-ConfigText

        if ($Mode -eq 'Schedule') {
            if (-not $config -or $config -notmatch '(?m)^\[\[kv_namespaces\]\]\r?$' -or $config -notmatch '(?m)^id\s*=\s*"[a-fA-F0-9-]{16,}"\r?$') {
                throw 'Setup config/KV binding is missing. Run setup mode before enabling schedule.'
            }
            $alreadyEnabled = $config -match '(?ms)^\[triggers\]\s*\r?\n[^\[]*?^crons\s*='
            if (-not $alreadyEnabled) {
                if ((& $Adapters.ConfirmSchedule) -cne 'COMMANDS-PASS') { throw 'Schedule confirmation did not match; no change was made.' }
                $config = $config.TrimEnd() + "`r`n`r`n[triggers]`r`ncrons = [`"17 */6 * * *`"]`r`n"
                Write-ConfigText $config
            }
            $null = Invoke-Wrangler @('--yes','wrangler@4.173.1','deploy','--config',$ConfigPath) $null
            if ($alreadyEnabled) { return 'reconciled' }
            return 'enabled'
        }

        $free = & $Adapters.ConfirmFree
        if ($free -cne 'FREE') { throw 'Stopped before modifying Cloudflare resources.' }
        try { $who = Invoke-Wrangler @('--yes','wrangler@4.173.1','whoami') $null }
        catch {
            $null = Invoke-Wrangler @('--yes','wrangler@4.173.1','login') $null
            $who = Invoke-Wrangler @('--yes','wrangler@4.173.1','whoami') $null
        }

        $token = & $Adapters.GetToken
        if ($token -notmatch '^\d+:[A-Za-z0-9_-]{20,}$') { throw 'Bot token format is invalid.' }
        $me = Invoke-Telegram 'getMe' @{} $token
        if (-not $me.result.username) { throw 'Telegram getMe returned no bot username.' }
        $oldHook = Invoke-Telegram 'getWebhookInfo' @{} $token
        $knownWorkerUrl = if ($config -match '(?m)^WORKER_URL\s*=\s*"(https://[^" ]+)"\r?$') { $Matches[1] } else { $null }
        if ($oldHook.result.url -and $oldHook.result.url -ne "$knownWorkerUrl/telegram") {
            if ((& $Adapters.ConfirmReplaceHook $oldHook.result.url) -cne 'REPLACE') { throw 'Existing webhook left untouched; setup stopped.' }
        }
        $previousBotUsername = if ($config -match '(?m)^BOT_USERNAME\s*=\s*"([^"\r\n]+)"') { $Matches[1] } else { $null }

        $namespaceId = $null
        if ($config) {
            if ($config -notmatch '(?m)^id\s*=\s*"([a-fA-F0-9-]{16,})"\r?$') { throw 'Existing local config has no valid KV namespace ID; it was not overwritten.' }
            $namespaceId = $Matches[1]
        } else {
            $namespaceListing = Invoke-Wrangler @('--yes','wrangler@4.173.1','kv','namespace','list') $null
            try { $namespaces = @(ConvertFrom-Json -InputObject ($namespaceListing -join "`n")) }
            catch { throw 'Could not read KV namespace inventory; stopped to avoid creating a duplicate.' }
            if ($namespaces.Count -eq 1 -and $namespaces[0] -is [array]) { $namespaces = @($namespaces[0]) }
            $matchingNamespaces = @()
            foreach ($entry in $namespaces) {
                if ($null -eq $entry) { continue }
                $titleProperty = $entry.PSObject.Properties['title']
                $idProperty = $entry.PSObject.Properties['id']
                if ($null -ne $titleProperty -and $null -ne $idProperty -and $titleProperty.Value -eq 'MACO_FX_WATCHES' -and $idProperty.Value -match '^[a-fA-F0-9-]{16,}$') { $matchingNamespaces += $entry }
            }
            if ($matchingNamespaces.Count -gt 1) { throw 'More than one matching KV namespace was returned; inspect Cloudflare before continuing.' }
            if ($matchingNamespaces.Count -eq 1) {
                $namespaceId = [string]$matchingNamespaces[0].id
            } else {
                $created = Invoke-Wrangler @('--yes','wrangler@4.173.1','kv','namespace','create','MACO_FX_WATCHES') $null
                if ($created -notmatch '(?im)\bid\b\s*[:=]\s*"?([a-f0-9-]{16,})') { throw 'KV namespace ID was not parsed; inspect Cloudflare before retrying.' }
                $namespaceId = $Matches[1]
            }
            $config = "name = `"$WorkerName`"`r`nmain = `"index.mjs`"`r`ncompatibility_date = `"2026-12-13`"`r`n`r`n[vars]`r`nFX_APP_URL = `"$AppUrl`"`r`nBOT_USERNAME = `"$($me.result.username)`"`r`n`r`n[[kv_namespaces]]`r`nbinding = `"FX_KV`"`r`nid = `"$namespaceId`"`r`n"
        }
        $config = [regex]::Replace($config, '(?m)^BOT_USERNAME\s*=\s*"[^"]*"', "BOT_USERNAME = `"$($me.result.username)`"")
        Write-ConfigText $config

        $deploy = Invoke-Wrangler @('--yes','wrangler@4.173.1','deploy','--config',$ConfigPath) $null
        if ($deploy -notmatch '(?im)(https://[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev(?:/[^\s]*)?)') { throw 'Worker URL missing from deploy output.' }
        $workerUrl = $Matches[1].TrimEnd('/')
        $config = [regex]::Replace($config, '(?m)^WORKER_URL\s*=\s*"[^"]*"\r?\n?', '')
        $config = [regex]::Replace($config, '(?m)^BOT_USERNAME\s*=\s*"[^"]*"', "BOT_USERNAME = `"$($me.result.username)`"`r`nWORKER_URL = `"$workerUrl`"")
        Write-ConfigText $config

        $listed = Invoke-Wrangler @('--yes','wrangler@4.173.1','secret','list','--format','json','--config',$ConfigPath) $null
        try { $secretNames = @($listed | ConvertFrom-Json | ForEach-Object { $_.name }) }
        catch { $secretNames = @([regex]::Matches(($listed -join "`n"), '"name"\s*:\s*"([^"]+)"') | ForEach-Object { $_.Groups[1].Value }) }
        if ($secretNames -contains 'TELEGRAM_BOT_TOKEN') {
            if (-not $previousBotUsername -or $previousBotUsername -ne $me.result.username) {
                throw 'The stored Worker bot token belongs to a different or unidentified bot. No secrets were changed.'
            }
        }

        $secretPath = "$ConfigPath.webhook-secret.dpapi"
        if ($secretNames -contains 'WEBHOOK_SECRET') {
            $webhookSecret = & $Adapters.LoadWebhookSecret $secretPath
            if (-not $webhookSecret) { throw 'Cloudflare already has WEBHOOK_SECRET but the local protected copy is missing. No secret was rotated.' }
        } else {
            $webhookSecret = New-MacoWebhookSecret
            & $Adapters.SaveWebhookSecret $secretPath $webhookSecret
            $null = Invoke-Wrangler @('--yes','wrangler@4.173.1','secret','put','WEBHOOK_SECRET','--config',$ConfigPath) $webhookSecret
        }

        if ($secretNames -notcontains 'TELEGRAM_BOT_TOKEN') {
            $null = Invoke-Wrangler @('--yes','wrangler@4.173.1','secret','put','TELEGRAM_BOT_TOKEN','--config',$ConfigPath) $token
        }
        if ($secretNames -notcontains 'FX_ALLOWED_CHAT_IDS') {
            $updates = $null
            if (-not $oldHook.result.url) { $updates = Invoke-Telegram 'getUpdates' @{ limit=100; allowed_updates='["message"]' } $token }
            $chatIds = @(& $Adapters.GetChatIds $updates $oldHook.result.url | ForEach-Object { [string]$_ })
            if (-not $chatIds.Count -or $chatIds.Count -gt 20 -or @($chatIds | Where-Object { $_ -notmatch '^-?\d+$' }).Count -or @($chatIds | Select-Object -Unique).Count -ne $chatIds.Count) {
                throw 'Select 1–20 unique numeric private chat IDs.'
            }
            if ($updates) {
                $available = @($updates.result | Where-Object { $_.message.chat.type -eq 'private' } | ForEach-Object { [string]$_.message.chat.id })
                foreach ($id in $chatIds) { if ($available -notcontains $id) { throw "Chat ID $id was not present in private updates." } }
            }
            $null = Invoke-Wrangler @('--yes','wrangler@4.173.1','secret','put','FX_ALLOWED_CHAT_IDS','--config',$ConfigPath) ($chatIds -join ',')
        }

        foreach ($route in @('openapi','agent-openapi','calculation/schema','snapshot','geography','commercial-quotes','commercial-log','discovery','observations/schema','catalog-proposals/schema')) {
            & $Adapters.HttpCheck "$workerUrl/api/v1/$route" 'GET'
        }
        & $Adapters.HttpCheck "$workerUrl/api/v1/calculate" 'POST_VALID'
        & $Adapters.HttpCheck "$workerUrl/api/v1/calculate" 'POST_INVALID_400'
        & $Adapters.HttpCheck "$workerUrl/telegram" 'POST_NO_SECRET_403'

        $commands = @(
            @{ command='fx'; description='Open MACO FX' }, @{ command='help'; description='Show commands' },
            @{ command='status'; description='Show data freshness' }, @{ command='rate'; description='Calculate a route' },
            @{ command='watch'; description='Manage route observations' }
        )
        $commandJson = ConvertTo-Json -InputObject $commands -Compress
        $null = Invoke-Telegram 'setMyCommands' @{ commands=$commandJson } $token
        $hookUrl = "$workerUrl/telegram"
        $null = Invoke-Telegram 'setWebhook' @{ url=$hookUrl; secret_token=$webhookSecret; allowed_updates='["message"]'; max_connections=5; drop_pending_updates=$false } $token
        $verified = Invoke-Telegram 'getWebhookInfo' @{} $token
        if ($verified.result.url -ne $hookUrl) { throw 'Webhook verification URL did not match the deployed Worker.' }
        & $Adapters.Info "Setup complete. Worker: $workerUrl. Schedule remains disabled."
        return 'setup-complete'
    }
    finally {
        $token = $null
        $webhookSecret = $null
        $me = $null
        $oldHook = $null
        $updates = $null
        $secretNames = $null
    }
}

Export-ModuleMember -Function Invoke-MacoTelegramSetup
