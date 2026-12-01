# Rocola de oficina - ayudante de Windows que usa "Iniciar Rocola.cmd" (D-032).
#
#   -Accion revisar   dice si los celulares pueden entrar: regla del firewall y red no "Publica".
#                     Sale con 0 si esta todo bien; si no, muestra que falta y sale con 1.
#   -Accion permitir  crea la regla del firewall y, si la red esta como "Publica", la pasa a
#                     "Privada". Pide permiso de administrador (UAC). 0 = listo, 1 = fallo,
#                     3 = la persona no dio el permiso.
#   -Accion acceso    crea el acceso directo "Rocola de oficina" en el escritorio.
#                     0 = se creo, 1 = ya existia o no se pudo.
#
# Solo texto sin acentos: Windows PowerShell 5.1 lee los .ps1 sin BOM como ANSI.
param(
    [ValidateSet('revisar', 'permitir', 'acceso')][string]$Accion = 'revisar',
    [int]$Port = 8000,
    [switch]$Elevado
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$RuleName = "Rocola $Port"

function Get-LanInterfaceIndex {
    # la misma interfaz que usa la rocola para el link (la que sale hacia internet)
    try { return (Find-NetRoute -RemoteIPAddress 8.8.8.8 -ErrorAction Stop | Select-Object -First 1).InterfaceIndex }
    catch { return $null }
}

function Get-PublicProfile {
    $idx = Get-LanInterfaceIndex
    if ($null -eq $idx) { return $null }
    $p = Get-NetConnectionProfile -InterfaceIndex $idx -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($p -and "$($p.NetworkCategory)" -eq 'Public') { return $p }
    return $null
}

function Test-Rule {
    # La regla sirve si esta activa y vale para redes privadas y de dominio (o para todas).
    # Profile: Any = 0, Domain = 1, Private = 2, Public = 4.
    $rules = @(Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue)
    foreach ($r in $rules) {
        if ("$($r.Enabled)" -ne 'True' -or "$($r.Direction)" -ne 'Inbound' -or "$($r.Action)" -ne 'Allow') { continue }
        $prof = [int]$r.Profile
        if ($prof -eq 0 -or ($prof -band 3) -eq 3) { return $true }
    }
    return $false
}

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return ([Security.Principal.WindowsPrincipal]$id).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

switch ($Accion) {
    'revisar' {
        $code = 0
        if (-not (Test-Rule)) {
            Write-Output "  - El firewall de Windows todavia no deja entrar a los celulares (puerto $Port)."
            $code = 1
        }
        $pub = Get-PublicProfile
        if ($pub) {
            Write-Output "  - La red `"$($pub.Name)`" esta como Publica: Windows bloquea a los demas equipos."
            $code = 1
        }
        exit $code
    }

    'permitir' {
        if (-not $Elevado -and -not (Test-Admin)) {
            # se vuelve a abrir este mismo script con permiso de administrador y se espera
            $argv = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"",
                      '-Accion', 'permitir', '-Port', "$Port", '-Elevado')
            try {
                $p = Start-Process -FilePath 'powershell.exe' -ArgumentList $argv -Verb RunAs -Wait -PassThru -WindowStyle Hidden
                exit $p.ExitCode
            } catch {
                exit 3
            }
        }
        try {
            $pub = Get-PublicProfile
            if ($pub) { Set-NetConnectionProfile -InterfaceIndex $pub.InterfaceIndex -NetworkCategory Private }
            Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
            New-NetFirewallRule -DisplayName $RuleName -Description 'Deja entrar a los celulares de la red a la Rocola de oficina.' `
                -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Private, Domain | Out-Null
            exit 0
        } catch {
            try {
                $log = Join-Path $Root 'data\permiso-error.txt'
                New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
                "$(Get-Date -Format s)  $_" | Out-File -FilePath $log -Encoding utf8
            } catch {}
            exit 1
        }
    }

    'acceso' {
        try {
            $lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Rocola de oficina.lnk'
            if (Test-Path -LiteralPath $lnk) { exit 1 }
            $s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
            $s.TargetPath = Join-Path $Root 'Iniciar Rocola.cmd'
            $s.WorkingDirectory = $Root
            $s.IconLocation = (Join-Path $Root 'static\rocola.ico') + ',0'
            $s.Description = 'Arranca la Rocola de oficina'
            $s.Save()
            exit 0
        } catch {
            exit 1
        }
    }
}
