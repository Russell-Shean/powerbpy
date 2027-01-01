<#
.SYNOPSIS
    No-op save: open a .pbip in Power BI Desktop, save it without changing
    anything, and close it. Used by pbipgen to learn what Desktop rewrites.

.DESCRIPTION
      1. launch Power BI Desktop on the project
      2. wait until its engine holds the project's tables (needs the SqlServer
         module, as refresh_with_desktop() does; without it, wait for the Save
         button and a fixed pause instead)
      3. click Save (Ctrl+S if the button can't be used)
      4. wait until the project's files stop changing; if nothing is written
         within -WriteTimeoutSeconds, report that and carry on
      5. close only the Desktop instance this script started
    Prints "WROTE <n> file(s)" or "NOTHING WRITTEN" as its last line.
    Exit code 0 on success, 1 with the reason on stderr.
#>
param(
    [Parameter(Mandatory = $true)][string]$PbipPath,
    [Parameter(Mandatory = $true)][string]$PbiExe,
    [int]$TimeoutSeconds = 300,
    [int]$WriteTimeoutSeconds = 60
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms, UIAutomationClient, UIAutomationTypes
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class PbipgenWindow {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr handle);
}
"@
$haveSqlServer = [bool](Get-Module -ListAvailable SqlServer)
if ($haveSqlServer) { Import-Module SqlServer }

$PbipPath = (Resolve-Path $PbipPath).Path
$projectDir = Split-Path $PbipPath -Parent
$reportName = [IO.Path]::GetFileNameWithoutExtension($PbipPath)
$modelDir = Join-Path $projectDir "$reportName.SemanticModel"
$expectedTables = @(Get-ChildItem (Join-Path $modelDir "definition\tables") -Filter *.tmdl -ErrorAction SilentlyContinue).Count
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)

function Write-Step([string]$Message) { Write-Host "$(Get-Date -Format HH:mm:ss) $Message" }

function Get-OurDesktops([int[]]$Before) {
    @(Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $Before -notcontains $_.Id })
}

function Find-EnginePort([int[]]$DesktopIds) {
    foreach ($engine in Get-CimInstance Win32_Process -Filter "Name = 'msmdsrv.exe'") {
        if ($DesktopIds -notcontains [int]$engine.ParentProcessId) { continue }
        $match = [regex]::Match([string]$engine.CommandLine, '-s\s+"([^"]+)"')
        if (-not $match.Success) { continue }
        $portFile = Get-ChildItem (Split-Path $match.Groups[1].Value -Parent) -Recurse -Filter msmdsrv.port.txt -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($portFile) {
            $port = (Get-Content $portFile.FullName -Encoding Unicode -Raw).Trim()
            if ($port) { return $port }
        }
    }
    return $null
}

function Test-ModelLoaded([string]$Port) {
    try {
        $catalogs = Invoke-ASCmd -Server "localhost:$Port" -Query 'SELECT [CATALOG_NAME] FROM $SYSTEM.DBSCHEMA_CATALOGS'
        $match = [regex]::Match($catalogs, "<CATALOG_NAME>(.+?)</CATALOG_NAME>")
        if (-not $match.Success) { return $false }
        $tables = Invoke-ASCmd -Server "localhost:$Port" -Database $match.Groups[1].Value -Query 'SELECT [Name] FROM $SYSTEM.TMSCHEMA_TABLES'
        return [regex]::Matches($tables, "<Name>").Count -ge $expectedTables
    }
    catch { return $false }
}

function Find-SaveButton([System.Diagnostics.Process[]]$Desktops) {
    $condition = New-Object Windows.Automation.AndCondition(
        (New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::NameProperty, "Save")),
        (New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::ControlTypeProperty, [Windows.Automation.ControlType]::Button)))
    $root = [Windows.Automation.AutomationElement]::RootElement
    foreach ($desktop in $Desktops) {
        $byProcess = New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::ProcessIdProperty, $desktop.Id)
        foreach ($window in $root.FindAll([Windows.Automation.TreeScope]::Children, $byProcess)) {
            $button = $window.FindFirst([Windows.Automation.TreeScope]::Descendants, $condition)
            if ($button) { return $button }
        }
    }
    return $null
}

function Get-FileTimes {
    $times = @{}
    foreach ($file in Get-ChildItem $projectDir -Recurse -File -ErrorAction SilentlyContinue) {
        $times[$file.FullName] = $file.LastWriteTimeUtc.Ticks
    }
    return $times
}

function Stop-OurDesktops([int[]]$Before) {
    $ours = Get-OurDesktops $Before
    foreach ($desktop in $ours) { try { $desktop.CloseMainWindow() | Out-Null } catch { } }
    $wait = (Get-Date).AddSeconds(30)
    while ((Get-OurDesktops $Before) -and (Get-Date) -lt $wait) { Start-Sleep -Seconds 1 }
    $ids = @($ours | ForEach-Object { $_.Id })
    foreach ($engine in Get-CimInstance Win32_Process -Filter "Name = 'msmdsrv.exe'") {
        if ($ids -contains [int]$engine.ParentProcessId) { Stop-Process -Id $engine.ProcessId -Force -ErrorAction SilentlyContinue }
    }
    Get-OurDesktops $Before | Stop-Process -Force -ErrorAction SilentlyContinue
}

$before = @(Get-Process PBIDesktop -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
Write-Step "Opening $PbipPath in Power BI Desktop"
Start-Process -FilePath $PbiExe -ArgumentList "`"$PbipPath`""

try {
    if ($haveSqlServer) {
        $port = $null
        while (-not $port) {
            if ((Get-Date) -gt $deadline) { throw "Power BI Desktop's engine didn't start within $TimeoutSeconds s" }
            Start-Sleep -Seconds 3
            $ids = @(Get-OurDesktops $before | ForEach-Object { $_.Id })
            if ($ids) { $port = Find-EnginePort $ids }
        }
        while (-not (Test-ModelLoaded $port)) {
            if ((Get-Date) -gt $deadline) { throw "The model didn't load within $TimeoutSeconds s" }
            Start-Sleep -Seconds 3
        }
        Write-Step "Model loaded"
    }

    $button = $null
    while (-not $button) {
        if ((Get-Date) -gt $deadline) { throw "Desktop's Save button didn't appear within $TimeoutSeconds s" }
        Start-Sleep -Seconds 2
        $button = Find-SaveButton (Get-OurDesktops $before)
    }
    # Let the report canvas finish loading before saving.
    Start-Sleep -Seconds $(if ($haveSqlServer) { 10 } else { 30 })

    $beforeSave = Get-FileTimes
    $clicked = $false
    try {
        $button = Find-SaveButton (Get-OurDesktops $before)
        if ($button -and $button.Current.IsEnabled) {
            $button.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
            $clicked = $true
            Write-Step "Clicked Save"
        }
    }
    catch { }
    if (-not $clicked) {
        foreach ($desktop in Get-OurDesktops $before) { [PbipgenWindow]::SetForegroundWindow($desktop.MainWindowHandle) | Out-Null }
        Start-Sleep -Seconds 1
        [Windows.Forms.SendKeys]::SendWait("^s")
        Write-Step "Save button not usable; sent Ctrl+S"
    }

    # Wait for files to change, then for them to stop changing for 5 s.
    $writeDeadline = (Get-Date).AddSeconds($WriteTimeoutSeconds)
    $changed = @()
    $signature = ""
    $stableSince = $null
    while ((Get-Date) -lt $writeDeadline) {
        Start-Sleep -Seconds 1
        $now = Get-FileTimes
        $current = @($now.Keys | Where-Object { -not $beforeSave.ContainsKey($_) -or $beforeSave[$_] -ne $now[$_] } | Sort-Object)
        if ($current.Count -eq 0) { continue }
        $currentSignature = ($current | ForEach-Object { "$_=$($now[$_])" }) -join "|"
        if ($currentSignature -ne $signature) { $changed = $current; $signature = $currentSignature; $stableSince = Get-Date; continue }
        if (((Get-Date) - $stableSince).TotalSeconds -ge 5) { break }
    }
    Stop-OurDesktops $before
    if ($changed.Count -gt 0) { Write-Output "WROTE $($changed.Count) file(s)" } else { Write-Output "NOTHING WRITTEN" }
    exit 0
}
catch {
    [Console]::Error.WriteLine("$_")
    Stop-OurDesktops $before
    exit 1
}
