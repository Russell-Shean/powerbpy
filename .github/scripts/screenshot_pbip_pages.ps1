<#
.SYNOPSIS
    Opens a .pbip project in Power BI Desktop once and saves a full-screen PNG
    of each report page.

.DESCRIPTION
    One Desktop session serves every page:
      1. sets pages.json -> activePageName to the first page and launches
         Power BI Desktop on the .pbip file
      2. waits until a Desktop window title shows the report name (the
         project has opened, not just the splash screen or "Untitled")
      3. waits until Desktop's local Analysis Services engine has a database
         holding all of the project's tables
      4. checks that every table already has rows (COUNTROWS through the
         engine). The workflow runs Dashboard.refresh_with_desktop() first, so
         the project has a data cache (.pbi/cache.abf) and opens with data;
         "data loaded from cache on open" is logged. If a table is empty, it
         falls back to a TMSL refresh sent straight to the engine and logs
         "NO DATA ON OPEN"
      5. for each page: selects its tab in Desktop's page tab bar (UI
         Automation, by the page's display name), waits until the page has
         drawn (its -PageReadyText is on the canvas, if given, and the UI
         text has stopped changing), closes Desktop's pop-ups, captures the
         screen, reads Desktop's UI Automation tree (visual titles, table
         cells, legends) and fails the page if it shows an error such as
         "Can't display the visual" or a blocked query, and records whether
         Desktop announced its "incomplete or no data" banner (see
         Get-BannerAnnouncements)
      6. closes Desktop (politely first, so it can write its trace logs)
    A page that fails is tried again in the same session. If the session
    itself fails (Desktop doesn't open, the model doesn't load), a new session
    is started, up to $MaxAttempts sessions, for the pages still missing.
    Every attempt saves its screenshot and visible UI text under
    <OutDir>/attempts; a page that never succeeds is saved as
    <page>-FAILED.png. Desktop's trace logs are copied to <OutDir>/traces.

    If -DaxQueryFile is given, the DAX queries in it (separated by blank
    lines) are run once against the loaded model and the results are saved
    to <OutDir>/dax-results.txt, so tests can check the data itself.

.NOTES
    Experimental. See CLAUDE_PLAN.md (section 2-C and issues 29-33) for the
    history. Switching tabs in one session replaced relaunching Desktop for
    every page, which took 3-4 minutes a page.
#>
param(
    [Parameter(Mandatory = $true)][string]$PbipPath,
    [Parameter(Mandatory = $true)][string]$OutDir,
    [int]$LaunchTimeoutSeconds = 600,
    [int]$ModelTimeoutSeconds = 300,
    # Longest wait for a page to draw after its tab is selected
    [int]$RenderTimeoutSeconds = 90,
    # The UI text must stay the same this long before a screenshot
    [int]$SettleSeconds = 4,
    [int]$MaxAttempts = 2,
    # Titles of Desktop pop-ups (teaching tips, banners) to close before each screenshot
    [string[]]$PopupTitles = @("Optimize your report for mobile", "Collaborate and share"),
    # "<page id>=<text>": text that is on the page's canvas once it has drawn
    [string[]]$PageReadyText = @(),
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
    "There's a problem",
    # Desktop's refresh dialog, e.g. "3 queries are blocked by the following error"
    "queries are blocked",
    "cyclic reference"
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
    Start-Sleep -Seconds 3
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
    # Desktop writes the port of its local Analysis Services instance here
    # (the Microsoft Store version uses the second folder).
    $root = @((Join-Path $env:LOCALAPPDATA "Microsoft\Power BI Desktop\AnalysisServicesWorkspaces"),
              (Join-Path $env:USERPROFILE "Microsoft\Power BI Desktop Store App\AnalysisServicesWorkspaces"))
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

function Get-BannerAnnouncements {
    # The visible banner is drawn inside the report's web content and isn't in
    # the UI Automation tree. But whenever Desktop shows it, it also announces
    # the text to screen readers through hidden "cdk-live-announcer" elements,
    # which are in the tree, and they stay there. Tested with Desktop
    # 2.161: three copies when a project opens without data, none when it
    # opens with its data cache. Returns the number of copies.
    $condition = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::NameProperty, $NoDataBanner)
    $count = 0
    foreach ($window in Get-DesktopWindows) {
        $count += @($window.FindAll([System.Windows.Automation.TreeScope]::Descendants, $condition)).Count
    }
    return $count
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

function Get-PowerBIUiText([string]$Path = "") {
    # Collect the name of every UI element in Power BI Desktop's windows
    # (including dialogs), write them to $Path (if given) and return them.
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
    if ($Path) { $names | Set-Content -Path $Path -Encoding utf8 }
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

function Select-PageTab([string]$DisplayName, [int]$TimeoutSeconds = 60) {
    # Desktop's page tab bar is a tab list; each page is a TabItem named
    # after the page's display name. It appears a few seconds after the
    # model has loaded, so keep looking. Returns how the tab was selected.
    $condition = New-Object System.Windows.Automation.AndCondition(
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $DisplayName)),
        (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::TabItem)))
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        foreach ($window in Get-DesktopWindows) {
            $tab = $window.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $condition)
            if (-not $tab) { continue }
            try {
                $tab.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select()
                $how = "selected"
            }
            catch { $how = Invoke-UiElement $tab }
            Hide-TabTooltip
            return $how
        }
        Start-Sleep -Seconds 2
    }
    throw "No page tab named '$DisplayName' in Desktop within $TimeoutSeconds s"
}

function Hide-TabTooltip {
    # Selecting a tab gives it keyboard focus, and Desktop then shows the
    # tab's name in a tooltip over the canvas, which would be in the
    # screenshot. Escape closes it (as in a browser); also keep the mouse
    # off the report.
    $bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    [PbiMouse]::SetCursorPos($bounds.Width - 5, [int]($bounds.Height / 2)) | Out-Null
    Start-Sleep -Milliseconds 500
    [System.Windows.Forms.SendKeys]::SendWait("{ESC}")
}

function Wait-ForPageDrawn([string]$ReadyText, [int]$TimeoutSeconds, [int]$Settle) {
    # Wait until $ReadyText (if any) is on the canvas and the UI text has not
    # changed for $Settle seconds. Returns a note for the log.
    $start = Get-Date
    $deadline = $start.AddSeconds($TimeoutSeconds)
    $previous = $null
    $stableSince = $null
    while ((Get-Date) -lt $deadline) {
        $text = @(Get-PowerBIUiText)
        $joined = $text -join "`n"
        $ready = (-not $ReadyText) -or ($text -contains $ReadyText) -or ($joined -like "*$ReadyText*")
        if ($ready -and $joined -eq $previous) {
            if (-not $stableSince) { $stableSince = Get-Date }
            if (((Get-Date) - $stableSince).TotalSeconds -ge $Settle) {
                return ("drawn after {0:n0} s" -f ((Get-Date) - $start).TotalSeconds)
            }
        }
        else { $stableSince = $null }
        $previous = $joined
        Start-Sleep -Seconds 1
    }
    if ($ReadyText -and -not ($previous -like "*$ReadyText*")) {
        throw "'$ReadyText' never appeared within $TimeoutSeconds s"
    }
    return "UI text still changing after $TimeoutSeconds s; capturing anyway"
}

function Open-Session([string]$Prefix) {
    # Launch Desktop on the project and wait until its model has data.
    # Returns @{ Port; Database }; writes the data log to "$Prefix-refresh.txt".
    $launchedAt = Get-Date
    Start-Process -FilePath $PbiExe -ArgumentList "`"$PbipPath`""
    Wait-ForProjectWindow -ReportName $reportName -TimeoutSeconds $LaunchTimeoutSeconds
    $port = Wait-ForAsPort -Since $launchedAt -TimeoutSeconds $ModelTimeoutSeconds
    $db = Wait-ForModel -Port $port -ExpectedTables $expectedTables `
        -TimeoutSeconds $ModelTimeoutSeconds -LogPath "$Prefix-engine.txt"
    $refreshLog = "$Prefix-refresh.txt"
    if (Wait-ForData -Port $port -Database $db -Tables $script:ModelTables `
            -TimeoutSeconds 60 -LogPath $refreshLog) {
        Add-Content -Path $refreshLog -Value "data loaded from cache on open"
    }
    else {
        Write-Warning "The project opened without data; falling back to a TMSL refresh"
        Add-Content -Path $refreshLog -Value "NO DATA ON OPEN; falling back to TMSL refresh"
        Invoke-ModelRefresh -Port $port -Database $db -LogPath "$Prefix-engine.txt"
        if (-not (Wait-ForData -Port $port -Database $db -Tables $script:ModelTables `
                    -TimeoutSeconds $ModelTimeoutSeconds -LogPath $refreshLog)) {
            throw "Tables are still empty after refreshing (see $refreshLog)"
        }
    }
    Write-Host ("Session ready after {0:n0} s" -f ((Get-Date) - $launchedAt).TotalSeconds)
    return @{ Port = $port; Database = $db }
}

function Save-Page([string]$PageId, [string]$Prefix, [string]$SessionLog) {
    # Show one page, capture it and check it. Throws if the page shows errors.
    $how = Select-PageTab $displayNames[$PageId]
    $note = Wait-ForPageDrawn -ReadyText $readyText[$PageId] `
        -TimeoutSeconds $RenderTimeoutSeconds -Settle $SettleSeconds
    Write-Host "$PageId '$($displayNames[$PageId])': tab $how, $note"
    Close-Popups -Titles $PopupTitles -LogPath "$Prefix-popups.txt"
    Start-Sleep -Seconds 1
    Save-Screenshot "$Prefix.png"
    $uiText = Get-PowerBIUiText "$Prefix-ui.txt"
    # The data was checked once for the session; each page gets a copy of
    # that log plus its own banner check.
    Copy-Item $SessionLog "$Prefix-refresh.txt" -Force
    Add-Content -Path "$Prefix-refresh.txt" -Value "page tab $how; $note"
    $announced = Get-BannerAnnouncements
    if ($announced) { Add-Content -Path "$Prefix-refresh.txt" -Value "BANNER ANNOUNCED: $announced copies at screenshot" }
    $visualErrors = Find-VisualErrors $uiText
    if ($visualErrors) {
        throw "Power BI shows errors on ${PageId}: $($visualErrors -join ' | ')"
    }
    foreach ($suffix in ".png", "-ui.txt", "-popups.txt", "-refresh.txt") {
        Copy-Item "$Prefix$suffix" (Join-Path $OutDir "$PageId$suffix")
    }
}

$PbipPath = (Resolve-Path $PbipPath).Path
$projectDir = Split-Path $PbipPath -Parent
$reportName = [System.IO.Path]::GetFileNameWithoutExtension($PbipPath)
$pagesDir = Join-Path $projectDir "$reportName.Report\definition\pages"
$pagesJsonPath = Join-Path $pagesDir "pages.json"
$tablesDir = Join-Path $projectDir "$reportName.SemanticModel\definition\tables"
$expectedTables = @(Get-ChildItem -Path $tablesDir -Filter *.tmdl -ErrorAction SilentlyContinue).Count
$attemptsDir = Join-Path $OutDir "attempts"
$daxResults = Join-Path $OutDir "dax-results.txt"
New-Item -ItemType Directory -Force -Path $OutDir, $attemptsDir | Out-Null

$pagesJson = Get-Content $pagesJsonPath -Raw | ConvertFrom-Json
$pageIds = @($pagesJson.pageOrder)
$displayNames = @{}
foreach ($pageId in $pageIds) {
    $displayNames[$pageId] = (Get-Content (Join-Path $pagesDir "$pageId\page.json") -Raw | ConvertFrom-Json).displayName
}
$readyText = @{}
foreach ($entry in $PageReadyText) {
    $id, $text = $entry -split "=", 2
    $readyText[$id] = $text
}
Write-Host "Pages found: $($pageIds -join ', '); tables expected: $expectedTables"

# Open on the first page.
$pagesJson.activePageName = $pageIds[0]
# Desktop rejects report files with a byte order mark, which Windows
# PowerShell 5.1's "Set-Content -Encoding utf8" writes; write without one.
[IO.File]::WriteAllText($pagesJsonPath, ($pagesJson | ConvertTo-Json -Depth 10),
    (New-Object System.Text.UTF8Encoding($false)))

$done = @{}
for ($session = 1; $session -le $MaxAttempts -and $done.Count -lt $pageIds.Count; $session++) {
    Write-Host "=== session $session of $MaxAttempts"
    $sessionPrefix = Join-Path $attemptsDir "session$session"
    try {
        $model = Open-Session $sessionPrefix
        if ($DaxQueryFile -and -not (Test-Path $daxResults)) {
            Invoke-DaxQueries -Port $model.Port -Database $model.Database -QueryFile $DaxQueryFile -OutPath $daxResults
        }
        foreach ($pageId in $pageIds) {
            if ($done[$pageId]) { continue }
            for ($try = 1; $try -le 2 -and -not $done[$pageId]; $try++) {
                $prefix = Join-Path $attemptsDir "$pageId-session$session-try$try"
                try {
                    Save-Page -PageId $pageId -Prefix $prefix -SessionLog "$sessionPrefix-refresh.txt"
                    $done[$pageId] = $true
                }
                catch {
                    Write-Warning "$pageId (session $session, try $try) failed: $_"
                    Save-Screenshot "$prefix-failed.png"
                    try { Get-PowerBIUiText "$prefix-failed-ui.txt" | Out-Null } catch { }
                }
            }
        }
    }
    catch {
        Write-Warning "Session $session failed: $_"
        Save-Screenshot "$sessionPrefix-failed.png"
        try { Get-PowerBIUiText "$sessionPrefix-failed-ui.txt" | Out-Null } catch { }
    }
    finally {
        Stop-PowerBI
    }
}

$failures = @($pageIds | Where-Object { -not $done[$_] })
foreach ($pageId in $failures) {
    $lastFailed = Get-ChildItem -Path $attemptsDir -Filter "$pageId-*-failed.png" -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime | Select-Object -Last 1
    if (-not $lastFailed) {
        $lastFailed = Get-ChildItem -Path $attemptsDir -Filter "session*-failed.png" -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime | Select-Object -Last 1
    }
    if ($lastFailed) { Copy-Item $lastFailed.FullName (Join-Path $OutDir "$pageId-FAILED.png") }
    else { New-Item -ItemType File -Path (Join-Path $OutDir "$pageId-FAILED.png") -Force | Out-Null }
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
