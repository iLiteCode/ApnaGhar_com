#Requires -RunAsAdministrator
<#
.SYNOPSIS
  Allows inbound TCP 80 and 443 (the public website) through Windows Firewall. Run from an Administrator PowerShell.
  -Remove deletes the rule again.
.DESCRIPTION
  Only ports 80/443 are opened. The admin panel (3000), API (8000), local site (4000) and monitor (9100) listen on
  127.0.0.1 only, and MongoDB (27017) listens on 127.0.0.1 only, so no rule is needed to keep them private.
#>
param([switch]$Remove)

$ErrorActionPreference = 'Stop'
$name = 'ApnaGhar public website (TCP 80, 443)'
Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue | Remove-NetFirewallRule
if ($Remove) { "Removed rule '$name'."; return }
New-NetFirewallRule -DisplayName $name -Direction Inbound -Action Allow -Protocol TCP -LocalPort 80, 443 -Profile Any | Out-Null
"Added rule '$name' (inbound TCP 80 and 443)."
