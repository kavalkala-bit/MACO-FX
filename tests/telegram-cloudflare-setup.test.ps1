$ErrorActionPreference = 'Stop'
Import-Module (Join-Path (Split-Path $PSScriptRoot -Parent) 'worker/TelegramCloudflare.Setup.psm1') -Force

function Assert-True($Condition,[string]$Message) { if (-not $Condition) { throw "ASSERTION FAILED: $Message" } }
function New-Harness {
    $global:TestHarnessState = @{
        Events = @(); Config = $null; Secrets = @{}; Namespaces = @(); ProtectedWebhook = $null; Hook = ''
        FailCommands = $false; FailHttpKind = $null; FailDeploy = $false; FailWebhookVerify = $false; FailConfigWrite = $false; TokenPrompts = 0; ScheduleConfirms = 0; ConfirmReplace = 'REPLACE'; ConfirmSchedule = 'COMMANDS-PASS'
    }
    $a = @{}
    $a.Wrangler = {
        param([string[]]$Arguments,[string]$SecretValue)
        $argsCopy = @($Arguments)
        $global:TestHarnessState.Events += ,([pscustomobject]@{ kind='wrangler'; args=$argsCopy; secret=$SecretValue })
        Assert-True ($argsCopy -contains 'wrangler@4.173.1') 'Wrangler version must be pinned for every call.'
        if ($argsCopy -contains 'whoami') { return 'authorized cloudflare account' }
        if ($argsCopy -contains 'login') { return 'login complete' }
        if ($argsCopy -contains 'kv' -and $argsCopy -contains 'list') { return (ConvertTo-Json -InputObject @($global:TestHarnessState.Namespaces) -Compress) }
        if ($argsCopy -contains 'create') { $global:TestHarnessState.Namespaces=@(@{title='MACO_FX_WATCHES';id='0123456789abcdef0123456789abcdef'});return 'id = "0123456789abcdef0123456789abcdef"' }
        if ($argsCopy -contains 'list') { return (ConvertTo-Json -InputObject @($global:TestHarnessState.Secrets.Keys | ForEach-Object { @{ name=$_ } }) -Compress) }
        if ($argsCopy -contains 'put') {
            $putIndex = [Array]::IndexOf($argsCopy,'put')
            $name = $argsCopy[$putIndex+1]
            $global:TestHarnessState.Secrets[$name] = $SecretValue
            return 'secret stored'
        }
        if ($argsCopy -contains 'deploy') { if ($global:TestHarnessState.FailDeploy) { $global:TestHarnessState.FailDeploy=$false; throw 'simulated deployment failure' }; return 'Uploaded https://maco-fx-bot.example-account.workers.dev' }
        throw "Unexpected Wrangler arguments: $($argsCopy -join ' ')"
    }
    $a.Telegram = {
        param($Method,$Body,$Token)
        $global:TestHarnessState.Events += ,([pscustomobject]@{ kind='telegram'; method=$Method; token=$Token; body=$Body })
        if ($Token -ne '123456789:abcdefghijklmnopqrstuvwxyzABCDEFGHIJK') { throw 'wrong token' }
        switch ($Method) {
            'getMe' { return @{ ok=$true; result=@{ username='maco_test_bot' } } }
            'getWebhookInfo' { if ($global:TestHarnessState.Hook -and $global:TestHarnessState.FailWebhookVerify) { $global:TestHarnessState.FailWebhookVerify=$false; throw 'simulated webhook verification failure' }; return @{ ok=$true; result=@{ url=$global:TestHarnessState.Hook } } }
            'getUpdates' { return @{ ok=$true; result=@(@{ message=@{ chat=@{ id=42; type='private' }; from=@{ username='owner' } } }) } }
            'setMyCommands' { if ($global:TestHarnessState.FailCommands) { $global:TestHarnessState.FailCommands=$false; throw 'simulated Telegram rejection' }; return @{ ok=$true; result=$true } }
            'setWebhook' { $global:TestHarnessState.Hook=$Body.url; return @{ ok=$true; result=$true } }
            'deleteWebhook' { throw 'deleteWebhook must never be called' }
            default { throw "Unexpected Telegram method: $Method" }
        }
    }
    $a.GetToken = { $global:TestHarnessState.TokenPrompts++; '123456789:abcdefghijklmnopqrstuvwxyzABCDEFGHIJK' }
    $a.GetChatIds = { param($Updates,$ExistingHook) return @('42') }
    $a.ConfirmFree = { 'FREE' }
    $a.ConfirmReplaceHook = { param($Url) $global:TestHarnessState.ConfirmReplace }
    $a.ConfirmSchedule = { $global:TestHarnessState.ScheduleConfirms++; $global:TestHarnessState.ConfirmSchedule }
    $a.ReadConfig = { param($Path) $global:TestHarnessState.Config }
    $a.WriteConfig = { param($Path,$Text) if($global:TestHarnessState.FailConfigWrite){$global:TestHarnessState.FailConfigWrite=$false;throw 'simulated local config write failure'};$global:TestHarnessState.Config=$Text }
    $a.SaveWebhookSecret = { param($Path,$Secret) $global:TestHarnessState.ProtectedWebhook=$Secret }
    $a.LoadWebhookSecret = { param($Path) $global:TestHarnessState.ProtectedWebhook }
    $a.HttpCheck = { param($Uri,$Kind) $global:TestHarnessState.Events += ,([pscustomobject]@{kind='http';route=$Uri;check=$Kind}); if ($global:TestHarnessState.FailHttpKind -eq $Kind) { throw 'simulated HTTP smoke failure' } }
    $a.Info = { param($Message) $global:TestHarnessState.Events += ,([pscustomobject]@{kind='info';message=$Message}) }
    return $a
}

function Invoke-TestSetup([string]$Mode='Setup',$Adapters) {
    Invoke-MacoTelegramSetup -Mode $Mode -ConfigPath 'C:\fake\wrangler.local.toml' -Adapters $Adapters
}

$passed = 0

# Full initial setup: pinned Wrangler, secure order, retained token through all Telegram API calls.
$a = New-Harness
$result = Invoke-TestSetup Setup $a
Assert-True ($result -eq 'setup-complete') 'Initial setup should complete.'
$tg = @($global:TestHarnessState.Events | Where-Object kind -eq 'telegram')
Assert-True (($tg | Where-Object { $_.method -eq 'setMyCommands' -or $_.method -eq 'setWebhook' -or $_.method -eq 'getWebhookInfo' } | Where-Object token -ne '123456789:abcdefghijklmnopqrstuvwxyzABCDEFGHIJK').Count -eq 0) 'Token must be present at command registration, webhook registration, and webhook verification.'
Assert-True (($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'telegram' -and $_.method -eq 'deleteWebhook' }).Count -eq 0) 'Setup must not delete a webhook.'
$setHookIndex = [Array]::FindIndex([object[]]$global:TestHarnessState.Events,[Predicate[object]]{ param($x) $x.kind -eq 'telegram' -and $x.method -eq 'setWebhook' })
$checkIndex = [Array]::FindIndex([object[]]$global:TestHarnessState.Events,[Predicate[object]]{ param($x) $x.kind -eq 'http' -and $x.check -eq 'POST_NO_SECRET_403' })
Assert-True ($checkIndex -lt $setHookIndex) 'Worker smoke checks must complete before webhook registration.'
$actualOrder = @($global:TestHarnessState.Events | Where-Object kind -ne 'info' | ForEach-Object {
    if ($_.kind -eq 'telegram') { "T:$($_.method)" }
    elseif ($_.kind -eq 'http') { "H:$($_.check)" }
    elseif ($_.args -contains 'whoami') { 'W:whoami' }
    elseif ($_.args -contains 'kv' -and $_.args -contains 'list') { 'W:kv-list' }
    elseif ($_.args -contains 'create') { 'W:kv-create' }
    elseif ($_.args -contains 'deploy') { 'W:deploy' }
    elseif ($_.args -contains 'list') { 'W:secret-list' }
    elseif ($_.args -contains 'put') { 'W:secret-put:' + $($_.args[[Array]::IndexOf($_.args,'put')+1]) }
})
$expectedOrder = @('W:whoami','T:getMe','T:getWebhookInfo','W:kv-list','W:kv-create','W:deploy','W:secret-list','W:secret-put:WEBHOOK_SECRET','W:secret-put:TELEGRAM_BOT_TOKEN','T:getUpdates','W:secret-put:FX_ALLOWED_CHAT_IDS','H:GET','H:GET','H:GET','H:GET','H:GET','H:GET','H:GET','H:GET','H:GET','H:GET','H:POST_VALID','H:POST_INVALID_400','H:POST_NO_SECRET_403','T:setMyCommands','T:setWebhook','T:getWebhookInfo')
Assert-True (($actualOrder -join '|') -eq ($expectedOrder -join '|')) "Unexpected setup call order: $($actualOrder -join ' -> ')"
$passed++

# If KV creation succeeds but the local config write fails, retry discovers and reuses the namespace by title.
$a = New-Harness
$global:TestHarnessState.FailConfigWrite = $true
try { Invoke-TestSetup Setup $a | Out-Null; throw 'Expected simulated local config write failure.' } catch { if ($_.Exception.Message -notmatch 'config write failure') { throw } }
$global:TestHarnessState.Events = @()
$result = Invoke-TestSetup Setup $a
Assert-True ($result -eq 'setup-complete') 'Setup should recover after local config persistence failure.'
Assert-True (@($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'wrangler' -and $_.args -contains 'create' }).Count -eq 0) 'Retry must reuse the namespace found in Wrangler inventory.'
$passed++

# Partial setup failure followed by retry: reuse KV and secrets; never delete/recreate/rotate.
$a = New-Harness
$global:TestHarnessState.FailCommands = $true
try { Invoke-TestSetup Setup $a | Out-Null; throw 'Expected simulated setMyCommands failure.' } catch { if ($_.Exception.Message -notmatch 'setMyCommands') { throw } }
$createCount = @($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'wrangler' -and $_.args -contains 'create' }).Count
$putCount = @($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'wrangler' -and $_.args -contains 'put' }).Count
$global:TestHarnessState.Events = @()
$a.Telegram = {
    param($Method,$Body,$Token)
    $global:TestHarnessState.Events += ,([pscustomobject]@{kind='telegram';method=$Method;token=$Token;body=$Body})
    if ($Token -ne '123456789:abcdefghijklmnopqrstuvwxyzABCDEFGHIJK') { throw 'wrong token' }
    switch ($Method) {
        'getMe' { return @{ok=$true;result=@{username='maco_test_bot'}} }
        'getWebhookInfo' { return @{ok=$true;result=@{url=$global:TestHarnessState.Hook}} }
        'setMyCommands' { return @{ok=$true;result=$true} }
        'setWebhook' { $global:TestHarnessState.Hook=$Body.url; return @{ok=$true;result=$true} }
        default { throw "Unexpected Telegram method on resume: $Method" }
    }
}
$result = Invoke-TestSetup Setup $a
Assert-True ($result -eq 'setup-complete') 'Retry should complete.'
Assert-True (@($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'wrangler' -and $_.args -contains 'create' }).Count -eq 0 -and $createCount -eq 1) 'Retry must reuse the KV namespace.'
Assert-True (@($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'wrangler' -and $_.args -contains 'put' }).Count -eq 0 -and $putCount -eq 3) 'Retry must not rotate already-created secrets.'
Assert-True (@($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'telegram' -and $_.method -eq 'getUpdates' }).Count -eq 0) 'Retry with stored chat allowlist must not poll updates again.'
$passed++

# Failure after Telegram accepted setWebhook: rerun verifies the existing URL without deleting or rotating anything.
$a = New-Harness
$global:TestHarnessState.FailWebhookVerify = $true
try { Invoke-TestSetup Setup $a | Out-Null; throw 'Expected simulated webhook verification failure.' } catch { if ($_.Exception.Message -notmatch 'getWebhookInfo') { throw } }
$createCount = @($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'wrangler' -and $_.args -contains 'create' }).Count
$putCount = @($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'wrangler' -and $_.args -contains 'put' }).Count
$global:TestHarnessState.Events = @()
$result = Invoke-TestSetup Setup $a
Assert-True ($result -eq 'setup-complete') 'Retry after webhook registration should finish verification.'
Assert-True (@($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'wrangler' -and $_.args -contains 'create' }).Count -eq 0 -and $createCount -eq 1) 'Webhook retry must reuse KV.'
Assert-True (@($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'wrangler' -and $_.args -contains 'put' }).Count -eq 0 -and $putCount -eq 3) 'Webhook retry must leave stored secrets unchanged.'
Assert-True (@($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'telegram' -and $_.method -eq 'getUpdates' -or $_.kind -eq 'telegram' -and $_.method -eq 'deleteWebhook' }).Count -eq 0) 'Webhook retry must not poll or delete a webhook.'
$passed++

# Schedule mode is isolated; it only changes config and deploys, and is idempotent.
$a = New-Harness
$global:TestHarnessState.Config = "name = `"maco-fx-bot`"`r`n`r`n[[kv_namespaces]]`r`nbinding = `"FX_KV`"`r`nid = `"0123456789abcdef0123456789abcdef`"`r`n"
$global:TestHarnessState.FailDeploy = $true
try { Invoke-TestSetup Schedule $a | Out-Null; throw 'Expected simulated cron deployment failure.' } catch { if ($_.Exception.Message -notmatch 'deployment failure') { throw } }
Assert-True ($global:TestHarnessState.Config -match '17 \*/6 \* \* \*') 'Cron config should persist so a partial deployment can be retried.'
Assert-True ($global:TestHarnessState.ScheduleConfirms -eq 1) 'Schedule confirmation should be requested once.'
$result = Invoke-TestSetup Schedule $a
Assert-True ($result -eq 'reconciled') 'Schedule retry should reconcile a partial activation.'
Assert-True ($global:TestHarnessState.Config -match '17 \*/6 \* \* \*') 'Expected six-hour cron expression.'
Assert-True (@($global:TestHarnessState.Events | Where-Object kind -eq 'telegram').Count -eq 0) 'Schedule mode must not call Telegram.'
Assert-True (@($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'wrangler' -and ($_.args -contains 'create' -or $_.args -contains 'put' -or $_.args -contains 'list') }).Count -eq 0) 'Schedule mode must not create KV or inspect/change secrets.'
Assert-True (@($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'wrangler' -and $_.args -contains 'deploy' }).Count -eq 2) 'Schedule retry should deploy again after the injected failure.'
$result = Invoke-TestSetup Schedule $a
Assert-True ($result -eq 'reconciled') 'Repeated schedule activation should remain idempotent.'
Assert-True (@($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'wrangler' -and $_.args -contains 'deploy' }).Count -eq 3) 'Repeated schedule activation should reconcile the current config.'
Assert-True ($global:TestHarnessState.TokenPrompts -eq 0) 'Schedule mode must never prompt for the bot token.'
$passed++

# Error path: smoke failure must stop before setWebhook and must not leak the token.
$a = New-Harness
$global:TestHarnessState.FailHttpKind = 'POST_VALID'
try { Invoke-TestSetup Setup $a | Out-Null; throw 'Expected simulated smoke failure.' } catch { Assert-True ($_.Exception.Message -notmatch '123456789:') 'Error must not contain token.' }
Assert-True (@($global:TestHarnessState.Events | Where-Object { $_.kind -eq 'telegram' -and $_.method -eq 'setWebhook' }).Count -eq 0) 'Smoke failure must stop before webhook registration.'
$passed++

Write-Output "PowerShell mocked deployment tests: $passed scenarios PASS"
