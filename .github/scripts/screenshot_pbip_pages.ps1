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
      5. refreshes the data by clicking Desktop's own Home > Refresh button and
         waits until every table has rows (COUNTROWS through the engine). A PBIP project has no cached data, so Desktop shows that
         banner until its own refresh runs. If the button can't be used, it
         falls back to a TMSL refresh sent straight to the engine (that loads
         the data but leaves the banner up)
      6. waits for visuals to render, closes Desktop's pop-ups (for example
         "Optimize your report for mobile"), then captures the screen
      7. reads Desktop's UI Automation tree and fails the page if any visual
         shows an error such as "Can't display the visual"
      8. closes Desktop (politely first, so it can write its trace logs)
    Each page gets up to $MaxAttempts attempts. Every attempt saves its
    screenshot, visible UI text and engine responses under <OutDir>/attempts.
    A page that never succeeds is saved as <page>-FAILED.png. Desktop's trace
    logs are copied to <OutDir>/traces at the end.

    If -DaxQueryFile is given, the DAX queries in it (separated by blank
    lines) are run once against the refreshed model and the results are saved
    to <OutDir>/dax-results.txt, so tests can check the data itself.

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
    # Titles of Desktop pop-ups (teaching tips, banners) to close before each screenshot
    [string[]]$PopupTitles = @("Optimize your report for mobile", "Collaborate and share"),
    [string]$DaxQueryFile = "",
    [string]$PbiExe = "C:\Program Files\Microsoft Power BI Desktop\bin\PBIDesktop.exe"
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class PbiMouse {
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint x, uint y, uint data, UIntPtr extra);
    public static void Click(int x, int y) {
        SetCursorPos(x, y);
        mouse_event(0x0002, 0, 0, 0, UIntPtr.Zero);  // left down
        mouse_event(0x0004, 0, 0, 0, UIntPtr.Zero);  // left up
    }
}
"@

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
                    $script:ModelTables = @($tables | ForEach-Object { $_.Groups[1].Value })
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

$NoDataBanner = "Some of the tables have incomplete or no data."

function Find-DesktopElement([string]$Name, $ControlType = $null) {
    $condition = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::NameProperty, $Name)
    if ($ControlType) {
        $condition = New-Object System.Windows.Automation.AndCondition($condition,
            (New-Object System.Windows.Automation.PropertyCondition(
                [System.Windows.Automation.AutomationElement]::ControlTypeProperty, $ControlType)))
    }
    foreach ($window in Get-DesktopWindows) {
        $element = $window.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $condition)
        if ($element) { return $element }
    }
    return $null
}

function Find-VisibleBanner([string]$LogPath = "") {
    # The banner's text is also present, hidden, in every view's screen-reader
    # text, so only count copies that are actually on screen. With -LogPath,
    # record every copy's properties for debugging.
    $condition = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::NameProperty, $NoDataBanner)
    $visible = $null
    foreach ($window in Get-DesktopWindows) {
        foreach ($element in $window.FindAll([System.Windows.Automation.TreeScope]::Descendants, $condition)) {
            try {
                $info = $element.Current
                $rect = $info.BoundingRectangle
                $onScreen = (-not $info.IsOffscreen) -and $rect.Width -gt 0 -and $rect.Height -gt 0
                if ($LogPath) {
                    Add-Content -Path $LogPath -Value ("banner copy: type={0} id='{1}' class='{2}' offscreen={3} rect={4}" -f `
                        $info.ControlType.ProgrammaticName, $info.AutomationId, $info.ClassName, $info.IsOffscreen, $rect)
                }
                if ($onScreen -and -not $visible) { $visible = $element }
            } catch { }
        }
    }
    return $visible
}

function Invoke-DesktopRefresh([string]$LogPath) {
    # Click Home > Refresh (and "Schema and data" if its drop-down opens).
    # Returns $true if a refresh was started; Wait-ForData decides whether it
    # actually loaded the data.
    Add-Content -Path $LogPath -Value "--- banner before refresh"
    Find-VisibleBanner -LogPath $LogPath | Out-Null
    $button = $null
    for ($i = 0; $i -lt 10 -and -not $button; $i++) {
        $button = Find-DesktopElement "Refresh" ([System.Windows.Automation.ControlType]::Button)
        if (-not $button) { Start-Sleep -Seconds 1 }
    }
    if (-not $button) {
        Add-Content -Path $LogPath -Value "Refresh button not found"
        return $false
    }
    $how = Invoke-UiElement $button
    Add-Content -Path $LogPath -Value "Refresh button $how at $(Get-Date -Format o)"
    # Home > Refresh is a split button: the element UI Automation finds can be
    # the drop-down half, which opens "Schema and data / Schema / Data"
    # instead of refreshing. Wait up to 10 s for that menu and pick an item.
    $menuItem = $null
    for ($i = 0; $i -lt 10 -and -not $menuItem; $i++) {
        Start-Sleep -Seconds 1
        $menuItem = Find-DesktopElement "Schema and data"
        if (-not $menuItem) {
            $menuItem = Find-DesktopElement "Data" ([System.Windows.Automation.ControlType]::MenuItem)
        }
    }
    if ($menuItem) {
        $how = Invoke-UiElement $menuItem
        Add-Content -Path $LogPath -Value "Refresh menu item '$($menuItem.Current.Name)' $how at $(Get-Date -Format o)"
    }
    return $true
}

function Wait-ForData([string]$Port, [string]$Database, [string[]]$Tables, [int]$TimeoutSeconds, [string]$LogPath) {
    # The only reliable sign a refresh has finished: every table has rows.
    # Polls COUNTROWS for all tables; returns $true when none is empty.
    $columns = for ($i = 0; $i -lt $Tables.Count; $i++) {
        $name = $Tables[$i].Replace("'", "''")
        "`"t$i`", COUNTROWS('$name')"
    }
    $query = "EVALUATE ROW(" + ($columns -join ", ") + ")"
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $xml = Invoke-ASCmd -Server "localhost:$Port" -Database $Database -Query $query
            $counts = @()
            for ($i = 0; $i -lt $Tables.Count; $i++) {
                $match = [regex]::Match($xml, "<_x005B_t${i}_x005D_>(\d+)</")
                $counts += $(if ($match.Success) { [int64]$match.Groups[1].Value } else { 0 })
            }
            $summary = ($Tables | ForEach-Object -Begin { $j = 0 } -Process { "$_=$($counts[$j])"; $j++ }) -join ", "
            if (@($counts | Where-Object { $_ -eq 0 }).Count -eq 0) {
                Add-Content -Path $LogPath -Value "data loaded at $(Get-Date -Format o): $summary"
                return $true
            }
            Add-Content -Path $LogPath -Value "waiting for data $(Get-Date -Format o): $summary"
        }
        catch {
            Add-Content -Path $LogPath -Value "row count query failed $(Get-Date -Format o): $_"
        }
        Start-Sleep -Seconds 10
    }
    return $false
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

function Find-PopupCloseButton($Label, $Window) {
    # Walk up from the pop-up's title to the pop-up itself, then find its
    # "Close" button. Stop before reaching anything nearly as wide as the
    # window, so the title bar's Close (which would quit Desktop) is never used.
    $walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
    $windowWidth = $Window.Current.BoundingRectangle.Width
    $nameCondition = New-Object System.Windows.Automation.OrCondition(
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, "Close")),
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, "Dismiss")))
    # The close button is often the title's next sibling.
    $sibling = $walker.GetNextSibling($Label)
    for ($i = 1; $i -le 3 -and $null -ne $sibling; $i++) {
        if ($sibling.Current.Name -in @("Close", "Dismiss")) { return $sibling }
        $inner = $sibling.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $nameCondition)
        if ($inner) { return $inner }
        $sibling = $walker.GetNextSibling($sibling)
    }
    $node = $Label
    for ($level = 1; $level -le 5; $level++) {
        $node = $walker.GetParent($node)
        if ($null -eq $node) { return $null }
        $rect = $node.Current.BoundingRectangle
        if ($rect.Width -ge 0.8 * $windowWidth) { return $null }
        $button = $node.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $nameCondition)
        if ($button) { return $button }
    }
    return $null
}

function Invoke-UiElement($Element) {
    try {
        $pattern = $Element.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
        $pattern.Invoke()
        return "invoked"
    }
    catch {
        # Some web-content buttons don't expose Invoke; click their centre instead.
        $rect = $Element.Current.BoundingRectangle
        [PbiMouse]::Click([int]($rect.X + $rect.Width / 2), [int]($rect.Y + $rect.Height / 2))
        return "clicked"
    }
}

function Close-Popups([string[]]$Titles, [string]$LogPath) {
    # Close every pop-up whose title is in $Titles. Checks again after each
    # round because closing one tip can reveal the next. Writes what it did
    # (and anything left open, as "STILL OPEN: <title>") to $LogPath.
    for ($round = 1; $round -le 3; $round++) {
        $found = @()
        foreach ($window in Get-DesktopWindows) {
            foreach ($title in $Titles) {
                $condition = New-Object System.Windows.Automation.PropertyCondition(
                    [System.Windows.Automation.AutomationElement]::NameProperty, $title)
                $label = $window.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $condition)
                if (-not $label) { continue }
                $found += $title
                $button = Find-PopupCloseButton $label $window
                if ($button) {
                    $how = Invoke-UiElement $button
                    Add-Content -Path $LogPath -Value "round ${round}: closed '$title' ($how)"
                }
                else {
                    Add-Content -Path $LogPath -Value "round ${round}: no close button found for '$title'"
                }
            }
        }
        if ($found.Count -eq 0) {
            Add-Content -Path $LogPath -Value "round ${round}: no pop-ups open"
            return
        }
        Start-Sleep -Seconds 2
    }
    foreach ($window in Get-DesktopWindows) {
        foreach ($title in $Titles) {
            $condition = New-Object System.Windows.Automation.PropertyCondition(
                [System.Windows.Automation.AutomationElement]::NameProperty, $title)
            if ($window.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $condition)) {
                Add-Content -Path $LogPath -Value "STILL OPEN: $title"
            }
        }
    }
}

function Invoke-DaxQueries([string]$Port, [string]$Database, [string]$QueryFile, [string]$OutPath) {
    # Run each query in $QueryFile (queries are separated by blank lines;
    # lines starting with // are comments) and save the raw results.
    $text = Get-Content -Path $QueryFile -Raw
    $queries = $text -split "(?:\r?\n){2,}" | ForEach-Object {
        ($_ -split "\r?\n" | Where-Object { $_ -notmatch '^\s*//' }) -join "`n"
    } | Where-Object { $_.Trim() }
    foreach ($query in $queries) {
        Add-Content -Path $OutPath -Value "=== QUERY`n$($query.Trim())`n=== RESULT"
        try {
            $result = Invoke-ASCmd -Server "localhost:$Port" -Database $Database -Query $query
            Add-Content -Path $OutPath -Value $result -Encoding utf8
        }
        catch {
            Add-Content -Path $OutPath -Value "ERROR: $_"
        }
    }
    Write-Host "Saved DAX results to $OutPath"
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
$daxResults = Join-Path $OutDir "dax-results.txt"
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
            $refreshLog = "$prefix-refresh.txt"
            $started = Invoke-DesktopRefresh -LogPath $refreshLog
            if (-not ($started -and (Wait-ForData -Port $port -Database $db -Tables $script:ModelTables `
                        -TimeoutSeconds $ModelTimeoutSeconds -LogPath $refreshLog))) {
                Write-Warning "Desktop's Refresh didn't load the data; falling back to a TMSL refresh"
                Add-Content -Path $refreshLog -Value "falling back to TMSL refresh"
                Invoke-ModelRefresh -Port $port -Database $db -LogPath "$prefix-engine.txt"
                if (-not (Wait-ForData -Port $port -Database $db -Tables $script:ModelTables `
                            -TimeoutSeconds $ModelTimeoutSeconds -LogPath $refreshLog)) {
                    throw "Tables are still empty after refreshing (see $refreshLog)"
                }
            }
            Add-Content -Path $refreshLog -Value "--- banner after refresh"
            Find-VisibleBanner -LogPath $refreshLog | Out-Null
            if ($DaxQueryFile -and -not (Test-Path $daxResults)) {
                Invoke-DaxQueries -Port $port -Database $db -QueryFile $DaxQueryFile -OutPath $daxResults
            }
            Start-Sleep -Seconds $RenderWaitSeconds
            Close-Popups -Titles $PopupTitles -LogPath "$prefix-popups.txt"
            Start-Sleep -Seconds 3
            Save-Screenshot "$prefix.png"
            $uiText = Get-PowerBIUiText "$prefix-ui.txt"
            if (Find-VisibleBanner) { Add-Content -Path "$prefix-refresh.txt" -Value "VISIBLE BANNER at screenshot" }
            $visualErrors = Find-VisualErrors $uiText
            if ($visualErrors) {
                throw "Power BI shows errors on ${pageId}: $($visualErrors -join ' | ')"
            }
            Copy-Item "$prefix.png" (Join-Path $OutDir "$pageId.png")
            Copy-Item "$prefix-ui.txt" (Join-Path $OutDir "$pageId-ui.txt")
            Copy-Item "$prefix-popups.txt" (Join-Path $OutDir "$pageId-popups.txt")
            Copy-Item "$prefix-refresh.txt" (Join-Path $OutDir "$pageId-refresh.txt") -ErrorAction SilentlyContinue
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
