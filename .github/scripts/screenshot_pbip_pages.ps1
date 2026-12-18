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
      3. waits until a Desktop window title shows the report name (the
         project has opened, not just the splash screen or "Untitled")
      4. waits until Desktop's local Analysis Services engine has a database
         holding all of the project's tables
      5. sends a full TMSL refresh to that engine (a PBIP project has no
         cached data, so visuals would otherwise be empty)
      6. waits for visuals to render, then captures the screen
      7. reads Desktop's UI Automation tree and fails the page if any visual
         shows an error such as "Can't display the visual"
      8. closes Desktop (politely first, so it can write its trace logs)
    Each page gets up to $MaxAttempts attempts. Every attempt saves its
    screenshot, visible UI text and engine responses under <OutDir>/attempts.
    A page that never succeeds is saved as <page>-FAILED.png. Desktop's trace
    logs are copied to <OutDir>/traces at the end.

.NOTES
    Experimental. See CLAUDE_PLAN.md (section 2-C) for the history.
#>
param(
    [Parameter(Mandatory = $true)][string]$PbipPath,
    [Parameter(Mandatory = $true)][string]$OutDir,
    [int]$LaunchTimeoutSeconds = 600,
    [int]$ModelTimeoutSeconds = 300,
    [int]$RenderWaitSeconds = 60,
    [int]$MaxAttempts = 2,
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
    # Ask nicely first so Desktop can flush its trace logs, then force it.
    foreach ($proc in Get-Process PBIDesktop -ErrorAction SilentlyContinue) {
        try { $proc.CloseMainWindow() | Out-Null } catch { }
    }
    $deadline = (Get-Date).AddSeconds(15)
    while ((Get-Process PBIDesktop -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 1
    }
    Get-Process PBIDesktop, msmdsrv -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 10
}

function Get-DesktopWindows {
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $windows = @()
    foreach ($proc in Get-Process PBIDesktop -ErrorAction SilentlyContinue) {
        $condition = New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::ProcessIdProperty, $proc.Id)
        $windows += @($root.FindAll([System.Windows.Automation.TreeScope]::Children, $condition))
    }
    return $windows
}

function Wait-ForProjectWindow([string]$ReportName, [int]$TimeoutSeconds) {
    # Desktop's title becomes "<report> - Power BI Desktop" once the project is open.
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        foreach ($window in Get-DesktopWindows) {
            try { $title = $window.Current.Name } catch { continue }
            if ($title -like "*$ReportName*") {
                Write-Host "Desktop window: $title"
                return
            }
        }
        Start-Sleep -Seconds 5
    }
    throw "No Power BI Desktop window showing '$ReportName' within $TimeoutSeconds s (project did not open)"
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

function Wait-ForModel([string]$Port, [int]$ExpectedTables, [int]$TimeoutSeconds, [string]$LogPath) {
    # Poll the engine until it has a database with all the project's tables.
    # Every response is appended to $LogPath for debugging.
    $server = "localhost:$Port"
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $catalogXml = Invoke-ASCmd -Server $server -Query 'SELECT [CATALOG_NAME] FROM $SYSTEM.DBSCHEMA_CATALOGS'
            Add-Content -Path $LogPath -Value "--- catalogs $(Get-Date -Format o)`n$catalogXml"
            $match = [regex]::Match($catalogXml, "<CATALOG_NAME>(.+?)</CATALOG_NAME>")
            if ($match.Success) {
                $db = $match.Groups[1].Value
                $tablesXml = Invoke-ASCmd -Server $server -Database $db -Query 'SELECT [Name] FROM $SYSTEM.TMSCHEMA_TABLES'
                Add-Content -Path $LogPath -Value "--- tables $(Get-Date -Format o)`n$tablesXml"
                $tables = [regex]::Matches($tablesXml, "<Name>(.+?)</Name>")
                if ($tables.Count -ge $ExpectedTables) {
                    Write-Host "Model $db has $($tables.Count) tables"
                    return $db
                }
            }
        }
        catch {
            Add-Content -Path $LogPath -Value "--- error $(Get-Date -Format o)`n$_"
        }
        Start-Sleep -Seconds 10
    }
    throw "The model did not load $ExpectedTables tables within $TimeoutSeconds s (see $LogPath)"
}

function Invoke-ModelRefresh([string]$Port, [string]$Database, [string]$LogPath) {
    $server = "localhost:$Port"
    Write-Host "Refreshing database $Database on $server"
    $tmsl = @{ refresh = @{ type = "full"; objects = @(@{ database = $Database }) } } | ConvertTo-Json -Depth 5
    $result = Invoke-ASCmd -Server $server -Query $tmsl
    Add-Content -Path $LogPath -Value "--- refresh $(Get-Date -Format o)`n$result"
    if ($result -match "<Error ") { throw "Refresh failed: $result" }
}

function Get-PowerBIUiText([string]$Path) {
    # Collect the name of every UI element in Power BI Desktop's windows
    # (including dialogs), write them to $Path and return them.
    $names = New-Object System.Collections.Generic.List[string]
    foreach ($window in Get-DesktopWindows) {
        $names.Add("=== WINDOW: $($window.Current.Name)")
        $all = $window.FindAll([System.Windows.Automation.TreeScope]::Descendants,
            [System.Windows.Automation.Condition]::TrueCondition)
        foreach ($element in $all) {
            try { $name = $element.Current.Name } catch { continue }
            if ($name) { $names.Add($name) }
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
$tablesDir = Join-Path $projectDir "$reportName.SemanticModel\definition\tables"
$expectedTables = @(Get-ChildItem -Path $tablesDir -Filter *.tmdl -ErrorAction SilentlyContinue).Count
$attemptsDir = Join-Path $OutDir "attempts"
New-Item -ItemType Directory -Force -Path $OutDir, $attemptsDir | Out-Null

$pagesJson = Get-Content $pagesJsonPath -Raw | ConvertFrom-Json
$pageIds = @($pagesJson.pageOrder)
Write-Host "Pages found: $($pageIds -join ', '); tables expected: $expectedTables"

$failures = @()
foreach ($pageId in $pageIds) {
    $pagesJson.activePageName = $pageId
    $pagesJson | ConvertTo-Json -Depth 10 | Set-Content -Path $pagesJsonPath -Encoding utf8
    $succeeded = $false

    for ($attempt = 1; $attempt -le $MaxAttempts -and -not $succeeded; $attempt++) {
        Write-Host "=== $pageId (attempt $attempt of $MaxAttempts)"
        $prefix = Join-Path $attemptsDir "$pageId-attempt$attempt"
        $launchedAt = Get-Date
        Start-Process -FilePath $PbiExe -ArgumentList "`"$PbipPath`""
        try {
            Wait-ForProjectWindow -ReportName $reportName -TimeoutSeconds $LaunchTimeoutSeconds
            $port = Wait-ForAsPort -Since $launchedAt -TimeoutSeconds $ModelTimeoutSeconds
            $db = Wait-ForModel -Port $port -ExpectedTables $expectedTables `
                -TimeoutSeconds $ModelTimeoutSeconds -LogPath "$prefix-engine.txt"
            Invoke-ModelRefresh -Port $port -Database $db -LogPath "$prefix-engine.txt"
            Start-Sleep -Seconds $RenderWaitSeconds
            Save-Screenshot "$prefix.png"
            $uiText = Get-PowerBIUiText "$prefix-ui.txt"
            $visualErrors = Find-VisualErrors $uiText
            if ($visualErrors) {
                throw "Power BI shows errors on ${pageId}: $($visualErrors -join ' | ')"
            }
            Copy-Item "$prefix.png" (Join-Path $OutDir "$pageId.png")
            Copy-Item "$prefix-ui.txt" (Join-Path $OutDir "$pageId-ui.txt")
            $succeeded = $true
        }
        catch {
            Write-Warning "$pageId attempt $attempt failed: $_"
            Save-Screenshot "$prefix-failed.png"
            try { Get-PowerBIUiText "$prefix-failed-ui.txt" | Out-Null } catch { }
        }
        finally {
            Stop-PowerBI
        }
    }

    if (-not $succeeded) {
        $failures += $pageId
        $lastFailed = Join-Path $attemptsDir "$pageId-attempt$MaxAttempts-failed.png"
        if (Test-Path $lastFailed) { Copy-Item $lastFailed (Join-Path $OutDir "$pageId-FAILED.png") }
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
