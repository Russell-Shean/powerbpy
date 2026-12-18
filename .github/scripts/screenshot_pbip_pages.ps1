<#
.SYNOPSIS
    Opens a .pbip project in Power BI Desktop once per report page and saves a
    full-screen PNG of each page.

.DESCRIPTION
    Power BI Desktop has no command-line way to switch pages, so this script
    uses the fact that Desktop opens a PBIR report on the page named in
    pages.json -> activePageName. For each page it:
      1. sets activePageName to that page
      2. launches Power BI Desktop on the .pbip file
      3. waits for Desktop's local Analysis Services engine to start
      4. sends a full TMSL refresh to that engine, because a PBIP project has
         no cached data and the visuals would otherwise be empty
      5. waits for visuals to render, then captures the screen
      6. reads Desktop's UI Automation tree and fails the page if any visual
         shows an error such as "Can't display the visual"; every visible
         text and every open dialog is saved to <page>-ui.txt for debugging
      7. closes Desktop
    A screenshot is saved even when a step fails, so the artifact shows what
    went wrong (an error dialog, a sign-in prompt and so on). Desktop's trace
    logs are copied to <OutDir>/traces at the end.

.NOTES
    Experimental: this has not been run on a GitHub-hosted runner yet.
#>
param(
    [Parameter(Mandatory = $true)][string]$PbipPath,
    [Parameter(Mandatory = $true)][string]$OutDir,
    [int]$LaunchTimeoutSeconds = 300,
    [int]$RenderWaitSeconds = 60,
    [string]$PbiExe = "C:\Program Files\Microsoft Power BI Desktop\bin\PBIDesktop.exe"
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

# Text Power BI shows on a visual (or in a dialog) when something is wrong.
$ErrorPatterns = @(
    "Can't display the visual",
    "Couldn't load the data",
    "Something's wrong with one or more fields",
    "Fix this",
    "Couldn't retrieve the data",
    "An error occurred",
    "There's a problem"
)

function Save-Screenshot([string]$Path) {
    $bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
    $gfx = [System.Drawing.Graphics]::FromImage($bmp)
    $gfx.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
    $bmp.Save($Path, [System.Drawing.Imaging.ImageFormat]::Png)
    $gfx.Dispose(); $bmp.Dispose()
    Write-Host "Saved $Path"
}

function Stop-PowerBI {
    Get-Process PBIDesktop, msmdsrv -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 10
}

function Wait-ForAsPort([datetime]$Since, [int]$TimeoutSeconds) {
    # Desktop writes the port of its local Analysis Services instance here.
    $root = Join-Path $env:LOCALAPPDATA "Microsoft\Power BI Desktop\AnalysisServicesWorkspaces"
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $portFile = Get-ChildItem -Path $root -Recurse -Filter "msmdsrv.port.txt" -ErrorAction SilentlyContinue |
            Where-Object { $_.LastWriteTime -ge $Since } |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($portFile) {
            $port = (Get-Content $portFile.FullName -Encoding Unicode -Raw).Trim()
            if ($port) { return $port }
        }
        Start-Sleep -Seconds 5
    }
    throw "Power BI Desktop's Analysis Services engine did not start within $TimeoutSeconds s"
}

function Invoke-ModelRefresh([string]$Port) {
    $server = "localhost:$Port"
    $catalogXml = Invoke-ASCmd -Server $server -Query 'SELECT [CATALOG_NAME] FROM $SYSTEM.DBSCHEMA_CATALOGS'
    $match = [regex]::Match($catalogXml, "<CATALOG_NAME>(.+?)</CATALOG_NAME>")
    if (-not $match.Success) { throw "Could not find the model database on $server" }
    $db = $match.Groups[1].Value
    Write-Host "Refreshing database $db on $server"
    $tmsl = @{ refresh = @{ type = "full"; objects = @(@{ database = $db }) } } | ConvertTo-Json -Depth 5
    $result = Invoke-ASCmd -Server $server -Query $tmsl
    if ($result -match "<Error ") { throw "Refresh failed: $result" }
}

function Get-PowerBIUiText([string]$Path) {
    # Collect the name of every UI element in Power BI Desktop's windows
    # (including dialogs), write them to $Path and return them.
    $names = New-Object System.Collections.Generic.List[string]
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    foreach ($proc in Get-Process PBIDesktop -ErrorAction SilentlyContinue) {
        $condition = New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::ProcessIdProperty, $proc.Id)
        $windows = $root.FindAll([System.Windows.Automation.TreeScope]::Children, $condition)
        foreach ($window in $windows) {
            $names.Add("=== WINDOW: $($window.Current.Name)")
            $all = $window.FindAll([System.Windows.Automation.TreeScope]::Descendants,
                [System.Windows.Automation.Condition]::TrueCondition)
            foreach ($element in $all) {
                try { $name = $element.Current.Name } catch { continue }
                if ($name) { $names.Add($name) }
            }
        }
    }
    $names | Set-Content -Path $Path -Encoding utf8
    return $names
}

function Find-VisualErrors([string[]]$UiText) {
    $found = @()
    foreach ($pattern in $ErrorPatterns) {
        $found += $UiText | Where-Object { $_ -like "*$pattern*" }
    }
    return $found | Select-Object -Unique
}

$PbipPath = (Resolve-Path $PbipPath).Path
$projectDir = Split-Path $PbipPath -Parent
$reportName = [System.IO.Path]::GetFileNameWithoutExtension($PbipPath)
$pagesJsonPath = Join-Path $projectDir "$reportName.Report\definition\pages\pages.json"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$pagesJson = Get-Content $pagesJsonPath -Raw | ConvertFrom-Json
$pageIds = @($pagesJson.pageOrder)
Write-Host "Pages found: $($pageIds -join ', ')"

$failures = @()
foreach ($pageId in $pageIds) {
    Write-Host "=== $pageId"
    $pagesJson.activePageName = $pageId
    $pagesJson | ConvertTo-Json -Depth 10 | Set-Content -Path $pagesJsonPath -Encoding utf8

    $launchedAt = Get-Date
    Start-Process -FilePath $PbiExe -ArgumentList "`"$PbipPath`""
    try {
        $port = Wait-ForAsPort -Since $launchedAt -TimeoutSeconds $LaunchTimeoutSeconds
        Invoke-ModelRefresh -Port $port
        Start-Sleep -Seconds $RenderWaitSeconds
        Save-Screenshot (Join-Path $OutDir "$pageId.png")
        $uiText = Get-PowerBIUiText (Join-Path $OutDir "$pageId-ui.txt")
        $visualErrors = Find-VisualErrors $uiText
        if ($visualErrors) {
            throw "Power BI shows errors on ${pageId}: $($visualErrors -join ' | ')"
        }
    }
    catch {
        Write-Warning "$pageId failed: $_"
        $failures += $pageId
        Save-Screenshot (Join-Path $OutDir "$pageId-FAILED.png")
        try { Get-PowerBIUiText (Join-Path $OutDir "$pageId-ui.txt") | Out-Null } catch { }
    }
    finally {
        Stop-PowerBI
    }
}

# Keep Desktop's own logs for debugging.
$traces = Join-Path $env:LOCALAPPDATA "Microsoft\Power BI Desktop\Traces"
if (Test-Path $traces) {
    Copy-Item -Path $traces -Destination (Join-Path $OutDir "traces") -Recurse -Force
}

if ($failures.Count -gt 0) {
    Write-Error "Screenshots failed for: $($failures -join ', ')"
    exit 1
}
