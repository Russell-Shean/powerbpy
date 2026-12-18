<#
.SYNOPSIS
    Opens a .pbip project in Power BI Desktop, loads its data and saves it, so
    Desktop writes the data cache (<name>.SemanticModel/.pbi/cache.abf).

.DESCRIPTION
    Called by powerbpy's Dashboard.refresh_with_desktop() on a temporary copy
    of the project. Steps:
      1. launch Power BI Desktop on the project
      2. find the Analysis Services engine Desktop started for it (the
         msmdsrv.exe child of the new PBIDesktop process) and its port
      3. wait until the engine holds the project's tables
      4. refresh every table with a TMSL command sent to that engine
      5. click Desktop's Save button (Ctrl+S if the button isn't found)
      6. wait until cache.abf is written and no longer growing
      7. close only the Desktop instance this script started

    Why not simpler routes (see CLAUDE_PLAN.md, issue 32):
      - Desktop's engine runs in "Diskless mode", which refuses the TMSL
        backup command, so the cache can't be written without Desktop's Save.
      - Clicking Desktop's own Refresh button sometimes fails with "A cyclic
        reference was encountered during evaluation"; the TMSL refresh hasn't.

    Needs the SqlServer PowerShell module (Invoke-ASCmd):
        Install-Module SqlServer -Scope CurrentUser
    Exit code 0 when cache.abf was written; otherwise 1, with the reason on
    stderr. If the POWERBPY_DIAGNOSTICS_DIR environment variable names a
    folder, a failure also saves a screenshot and Desktop's UI text there.
#>
param(
    [Parameter(Mandatory = $true)][string]$PbipPath,
    [Parameter(Mandatory = $true)][string]$PbiExe,
    [int]$TimeoutSeconds = 600
)

$ErrorActionPreference = "Stop"

if (-not (Get-Module -ListAvailable SqlServer)) {
    [Console]::Error.WriteLine("The SqlServer PowerShell module is needed to refresh the model. Install it with: Install-Module SqlServer -Scope CurrentUser")
    exit 1
}
Import-Module SqlServer
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, UIAutomationClient, UIAutomationTypes
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class PowerBpyWindow {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr handle);
}
"@

$PbipPath = (Resolve-Path $PbipPath).Path
$projectDir = Split-Path $PbipPath -Parent
$reportName = [IO.Path]::GetFileNameWithoutExtension($PbipPath)
$modelDir = Join-Path $projectDir "$reportName.SemanticModel"
$cachePath = Join-Path $modelDir ".pbi\cache.abf"
$expectedTables = @(Get-ChildItem (Join-Path $modelDir "definition\tables") -Filter *.tmdl -ErrorAction SilentlyContinue).Count
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)

function Write-Step([string]$Message) { Write-Host "$(Get-Date -Format HH:mm:ss) $Message" }

function Get-OurDesktops([int[]]$Before) {
    @(Get-Process PBIDesktop -ErrorAction SilentlyContinue | Where-Object { $Before -notcontains $_.Id })
}

function Find-EnginePort([int[]]$DesktopIds, [datetime]$Since) {
    # The engine is a child process of Desktop; its -s argument is its data
    # folder, which holds msmdsrv.port.txt.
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
    # Fallback: the newest port file written since launch (MSI and Store installs
    # keep their workspaces in different folders).
    $roots = @((Join-Path $env:LOCALAPPDATA "Microsoft\Power BI Desktop\AnalysisServicesWorkspaces"),
               (Join-Path $env:USERPROFILE "Microsoft\Power BI Desktop Store App\AnalysisServicesWorkspaces"))
    $portFile = Get-ChildItem $roots -Recurse -Filter msmdsrv.port.txt -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -ge $Since } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($portFile) { return (Get-Content $portFile.FullName -Encoding Unicode -Raw).Trim() }
    return $null
}

function Get-ModelDatabase([string]$Port) {
    try {
        $catalogs = Invoke-ASCmd -Server "localhost:$Port" -Query 'SELECT [CATALOG_NAME] FROM $SYSTEM.DBSCHEMA_CATALOGS'
        $match = [regex]::Match($catalogs, "<CATALOG_NAME>(.+?)</CATALOG_NAME>")
        if (-not $match.Success) { return $null }
        $db = $match.Groups[1].Value
        $tables = Invoke-ASCmd -Server "localhost:$Port" -Database $db -Query 'SELECT [Name] FROM $SYSTEM.TMSCHEMA_TABLES'
        if ([regex]::Matches($tables, "<Name>").Count -ge $expectedTables) { return $db }
    }
    catch { }
    return $null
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

function Save-Diagnostics([System.Diagnostics.Process[]]$Desktops) {
    $dir = $env:POWERBPY_DIAGNOSTICS_DIR
    if (-not $dir) { return }
    try {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        $bounds = [Windows.Forms.Screen]::PrimaryScreen.Bounds
        $bitmap = New-Object Drawing.Bitmap $bounds.Width, $bounds.Height
        $graphics = [Drawing.Graphics]::FromImage($bitmap)
        $graphics.CopyFromScreen($bounds.Location, [Drawing.Point]::Empty, $bounds.Size)
        $bitmap.Save((Join-Path $dir "refresh-failed.png"), [Drawing.Imaging.ImageFormat]::Png)
        $graphics.Dispose(); $bitmap.Dispose()
        $names = New-Object System.Collections.Generic.List[string]
        $root = [Windows.Automation.AutomationElement]::RootElement
        foreach ($desktop in $Desktops) {
            $byProcess = New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::ProcessIdProperty, $desktop.Id)
            foreach ($window in $root.FindAll([Windows.Automation.TreeScope]::Children, $byProcess)) {
                $names.Add("=== WINDOW: $($window.Current.Name)")
                foreach ($element in $window.FindAll([Windows.Automation.TreeScope]::Descendants, [Windows.Automation.Condition]::TrueCondition)) {
                    try { if ($element.Current.Name) { $names.Add($element.Current.Name) } } catch { }
                }
            }
        }
        [IO.File]::WriteAllLines((Join-Path $dir "refresh-failed-ui.txt"), $names)
    }
    catch { Write-Step "Couldn't save diagnostics: $_" }
}

function Stop-OurDesktops([int[]]$Before) {
    $ours = Get-OurDesktops $Before
    foreach ($desktop in $ours) { try { $desktop.CloseMainWindow() | Out-Null } catch { } }
    $wait = (Get-Date).AddSeconds(20)
    while ((Get-OurDesktops $Before) -and (Get-Date) -lt $wait) { Start-Sleep -Seconds 1 }
    $ids = @($ours | ForEach-Object { $_.Id })
    foreach ($engine in Get-CimInstance Win32_Process -Filter "Name = 'msmdsrv.exe'") {
        if ($ids -contains [int]$engine.ParentProcessId) { Stop-Process -Id $engine.ProcessId -Force -ErrorAction SilentlyContinue }
    }
    Get-OurDesktops $Before | Stop-Process -Force -ErrorAction SilentlyContinue
}

$before = @(Get-Process PBIDesktop -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
Remove-Item $cachePath -ErrorAction SilentlyContinue
$launched = Get-Date
Write-Step "Opening $PbipPath in Power BI Desktop"
Start-Process -FilePath $PbiExe -ArgumentList "`"$PbipPath`""

try {
    $port = $null
    while (-not $port) {
        if ((Get-Date) -gt $deadline) { throw "Power BI Desktop's engine didn't start within $TimeoutSeconds s" }
        Start-Sleep -Seconds 3
        $ids = @(Get-OurDesktops $before | ForEach-Object { $_.Id })
        if ($ids) { $port = Find-EnginePort $ids $launched }
    }
    Write-Step "Engine on port $port"

    $db = $null
    while (-not $db) {
        if ((Get-Date) -gt $deadline) { throw "The model didn't load $expectedTables tables within $TimeoutSeconds s" }
        Start-Sleep -Seconds 3
        $db = Get-ModelDatabase $port
    }
    Write-Step "Model loaded; refreshing"

    $tmsl = @{ refresh = @{ type = "full"; objects = @(@{ database = $db }) } } | ConvertTo-Json -Depth 5
    $result = Invoke-ASCmd -Server "localhost:$port" -Query $tmsl
    if ($result -match "<Error ") {
        $reason = [regex]::Match($result, 'Description="([^"]*)"').Groups[1].Value
        throw "Refreshing the data failed: $reason"
    }
    Write-Step "Data refreshed; saving"

    # Give Desktop a moment to notice the refreshed model before saving.
    Start-Sleep -Seconds 5
    $button = $null
    for ($i = 0; $i -lt 20 -and -not $button; $i++) {
        $button = Find-SaveButton (Get-OurDesktops $before)
        if (-not $button) { Start-Sleep -Seconds 1 }
    }
    if ($button) {
        $button.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
        Write-Step "Clicked Save"
    }
    else {
        foreach ($desktop in Get-OurDesktops $before) { [PowerBpyWindow]::SetForegroundWindow($desktop.MainWindowHandle) | Out-Null }
        Start-Sleep -Seconds 1
        [Windows.Forms.SendKeys]::SendWait("^s")
        Write-Step "Save button not found; sent Ctrl+S"
    }

    # Wait for cache.abf to appear and stop changing.
    $lastSize = -1
    while ($true) {
        if ((Get-Date) -gt $deadline) { throw "Power BI Desktop didn't write $cachePath within $TimeoutSeconds s" }
        Start-Sleep -Seconds 3
        if (-not (Test-Path $cachePath)) { continue }
        $size = (Get-Item $cachePath).Length
        if ($size -gt 0 -and $size -eq $lastSize) { break }
        $lastSize = $size
    }
    Write-Step "Saved the data cache ($lastSize bytes)"
}
catch {
    [Console]::Error.WriteLine("$_")
    Save-Diagnostics (Get-OurDesktops $before)
    Stop-OurDesktops $before
    exit 1
}
Stop-OurDesktops $before
exit 0
