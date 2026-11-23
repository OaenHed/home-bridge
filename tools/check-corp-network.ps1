# Is it safe to bring up a personal tunnel on this machine right now?
#
#   powershell -File tools\check-corp-network.ps1
#
# Exit 0 = clear, exit 1 = do not proceed.
#
# Detection notes, learned the hard way on 2026-11-15:
#
#  * PanGPA and PanGPS run ALL THE TIME, connected or not. Testing for the
#    processes reports "VPN active" permanently and is useless. The real
#    signal is the PANGP virtual adapter's status - Disabled/Down means not
#    connected, Up means connected.
#
#  * csc_umbrellaagent is Cisco Umbrella's roaming client. It enforces
#    corporate DNS/content policy on ANY network, including hotel wifi, and
#    it is what blocks Tailscale here.

$blocked = $false

$gpAdapter = Get-NetAdapter -ErrorAction SilentlyContinue |
    Where-Object { $_.InterfaceDescription -like '*PANGP*' }

if ($gpAdapter -and ($gpAdapter | Where-Object { $_.Status -eq 'Up' })) {
    Write-Output "BLOCKED: GlobalProtect is CONNECTED (PANGP adapter is Up)."
    Write-Output "         Do not bring up Tailscale or any personal tunnel."
    $blocked = $true
} elseif ($gpAdapter) {
    $state = ($gpAdapter | Select-Object -First 1).Status
    Write-Output "ok     : GlobalProtect installed but not connected (adapter $state)."
} else {
    Write-Output "ok     : no GlobalProtect adapter present."
}

$umbrella = Get-Service -Name 'csc_umbrellaagent' -ErrorAction SilentlyContinue
if ($umbrella -and $umbrella.Status -eq 'Running') {
    Write-Output "NOTE   : Cisco Umbrella roaming client is running."
    Write-Output "         Corporate DNS/content policy applies on every network."
    Write-Output "         Tailscale is blocked by it (403 via an Umbrella-issued cert)."
    $blocked = $true
}

if ($blocked) {
    Write-Output ""
    Write-Output "=> Do not proceed with a personal tunnel from this machine."
    exit 1
}

Write-Output ""
Write-Output "=> Clear to proceed."
exit 0
