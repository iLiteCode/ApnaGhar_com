<#
.SYNOPSIS
  Runs the ApnaGhar website on this PC's public IPv4 address (no domain, no tunnel, no hosting).

.DESCRIPTION
  status      Addresses, exposure switch, listeners and certificate.
  expose      Accept connections from the network on ports 80/443 (PUBLIC_BIND=0.0.0.0). Ask before using on a shared network.
  private     Back to this PC only (PUBLIC_BIND=127.0.0.1).
  check       Ask outside servers (check-host.net) whether http://<public ip>/gateway/health answers from the internet.
  issue       Get a Let's Encrypt certificate for the public IP (needs inbound port 80). -DryRun tests without keeping it.
  renew       Renew the certificate if due and reload the web server. IP certificates last about 6 days.
  schedule    Run "renew" every 12 hours with Windows Task Scheduler.
  unschedule  Remove that task.

  Over plain HTTP the public site shows no listings and allows no sign-in or payment: those start working once HTTPS does.

.EXAMPLE
  .\scripts\public-site.ps1 status
  .\scripts\public-site.ps1 expose
  .\scripts\public-site.ps1 check
  .\scripts\public-site.ps1 issue -DryRun -AcceptTerms
  .\scripts\public-site.ps1 issue -AcceptTerms
#>
param(
    [Parameter(Mandatory, Position = 0)][ValidateSet('status', 'expose', 'private', 'check', 'issue', 'renew', 'schedule', 'unschedule')][string]$Action,
    [switch]$DryRun,
    [switch]$AcceptTerms     # accepts the Let's Encrypt Subscriber Agreement (required for "issue")
)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$envFile = Join-Path $root '.env'
$certName = 'apnaghar-ip'
$image = 'certbot/certbot:v5.11.0'
$gateway = 'apnaghar-nginx-1'
$taskName = 'ApnaGhar HTTPS certificate renewal'
$volumes = @('-v', 'apnaghar_public_certs:/etc/letsencrypt', '-v', 'apnaghar_public_acme:/var/www/acme')

function Get-EnvValue([string]$Key) {
    $line = [System.IO.File]::ReadAllLines($envFile) | Where-Object { $_ -match "^$Key=" } | Select-Object -Last 1
    if ($line) { return $line.Substring($Key.Length + 1).Trim() }
    return ''
}

function Set-EnvValue([string]$Key, [string]$Value) {
    $lines = [System.Collections.Generic.List[string]]([System.IO.File]::ReadAllLines($envFile))
    $found = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match "^$Key=") { $lines[$i] = "$Key=$Value"; $found = $true }
    }
    if (-not $found) { $lines.Add("$Key=$Value") }
    [System.IO.File]::WriteAllLines($envFile, $lines, (New-Object System.Text.UTF8Encoding $false))
}

function Invoke-Docker {
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "docker $($args[0]) failed with exit code $LASTEXITCODE" }
}

function Get-PublicIp {
    try { return (Invoke-RestMethod -Uri 'https://api.ipify.org' -TimeoutSec 15).ToString().Trim() } catch { return '' }
}

function Assert-PublicIp {
    $configured = Get-EnvValue 'PUBLIC_IP'
    if (-not $configured) { throw 'PUBLIC_IP is not set in .env' }
    $current = Get-PublicIp
    if ($current -and $current -ne $configured) {
        throw "Your public IP is now $current but .env says PUBLIC_IP=$configured. Update PUBLIC_IP, ALLOWED_HOSTS, CORS_ALLOWED_ORIGINS and CSRF_TRUSTED_ORIGINS in .env, then: docker compose up -d"
    }
    return $configured
}

function Update-Gateway {
    Invoke-Docker exec $gateway /docker-entrypoint.d/40-public-site.sh
    Invoke-Docker exec $gateway nginx -t -q
    Invoke-Docker exec $gateway nginx -s reload
}

Set-Location $root
switch ($Action) {
    'status' {
        $ip = Get-EnvValue 'PUBLIC_IP'
        "configured public IP : $ip"
        "current public IP    : $(Get-PublicIp)"
        "LAN IP (configured)  : $(Get-EnvValue 'LAN_IP')"
        "PUBLIC_BIND          : $(Get-EnvValue 'PUBLIC_BIND')"
        'listening on 80/443  :'
        Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in 80, 443 } |
            ForEach-Object { "    $($_.LocalAddress):$($_.LocalPort)" }
        'certificate          :'
        Invoke-Docker run --rm @volumes $image certificates
    }
    'expose' {
        Set-EnvValue 'PUBLIC_BIND' '0.0.0.0'
        Invoke-Docker compose up -d --no-deps nginx
        "Ports 80 and 443 now accept connections from the network. Router: forward TCP 80 and 443 to $(Get-EnvValue 'LAN_IP'), nothing else."
        'Undo with: .\scripts\public-site.ps1 private'
    }
    'private' {
        Set-EnvValue 'PUBLIC_BIND' '127.0.0.1'
        Invoke-Docker compose up -d --no-deps nginx
        'Ports 80 and 443 are reachable from this PC only.'
    }
    'check' {
        $ip = Assert-PublicIp
        $scheme = 'http'
        $target = [uri]::EscapeDataString("${scheme}://$ip/gateway/health")
        $headers = @{ Accept = 'application/json' }
        $job = Invoke-RestMethod -Uri "https://check-host.net/check-http?host=$target&max_nodes=4" -Headers $headers -TimeoutSec 20
        "asked $(@($job.nodes.PSObject.Properties).Count) outside servers; report: $($job.permanent_link)"
        Start-Sleep -Seconds 15
        $result = Invoke-RestMethod -Uri "https://check-host.net/check-result/$($job.request_id)" -Headers $headers -TimeoutSec 20
        foreach ($node in $job.nodes.PSObject.Properties) {
            $country = $node.Value[1]
            $r = $result.($node.Name)
            if ($null -eq $r) { "  ${country}: no answer yet"; continue }
            $first = $r[0]
            if ($first[0] -eq 1) { "  ${country}: reachable (HTTP $($first[3]) in $($first[1]) s)" } else { "  ${country}: NOT reachable ($($first[2]))" }
        }
        'With HTTPS active, port 80 answers 301 (redirect): that also proves the site is reachable.'
    }
    'issue' {
        if (-not $AcceptTerms) { throw "Read https://letsencrypt.org/repository/ and add -AcceptTerms to agree to Let's Encrypt's Subscriber Agreement." }
        $ip = Assert-PublicIp
        $certbot = @('certonly', '--webroot', '-w', '/var/www/acme', '--preferred-profile', 'shortlived', '--ip-address', $ip,
            '--cert-name', $certName, '--non-interactive', '--agree-tos', '--register-unsafely-without-email')
        if ($DryRun) { $certbot += '--dry-run' }
        Invoke-Docker run --rm @volumes $image @certbot
        if ($DryRun) { 'Dry run succeeded: port 80 is reachable from the internet. Now run: .\scripts\public-site.ps1 issue -AcceptTerms'; break }
        Update-Gateway
        "HTTPS is active: https://$ip"
        'Now run: .\scripts\public-site.ps1 schedule'
    }
    'renew' {
        $log = Join-Path $root 'https-renew.log'
        "--- $(Get-Date -Format s)" | Out-File -FilePath $log -Append -Encoding utf8
        try {
            Assert-PublicIp | Out-Null
            Invoke-Docker run --rm @volumes $image renew --cert-name $certName --non-interactive 2>&1 | Out-File -FilePath $log -Append -Encoding utf8
            Update-Gateway 2>&1 | Out-File -FilePath $log -Append -Encoding utf8
        } catch {
            "FAILED: $($_.Exception.Message)" | Out-File -FilePath $log -Append -Encoding utf8
            throw
        }
    }
    'schedule' {
        $taskAction = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`" renew"
        $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(10) -RepetitionInterval (New-TimeSpan -Hours 12)
        $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
        Register-ScheduledTask -TaskName $taskName -Action $taskAction -Trigger $trigger -Settings $settings -Force | Out-Null
        "Scheduled '$taskName' every 12 hours (log: https-renew.log). Docker Desktop must be running."
    }
    'unschedule' {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
        "Removed '$taskName'."
    }
}
