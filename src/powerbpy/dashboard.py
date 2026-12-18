'''Use these methods to create new dashboard, load existing dashboards, add datasets to the dashboard, and get information about pages and measures'''

import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from importlib import resources

import pandas as pd  # pylint: disable=import-error

from powerbpy._helpers import unquote_tmdl_name

_REFRESH_HINT = (
    "Power BI Desktop opens a new project without data (\"Some of the tables have incomplete "
    "or no data\") until it has been refreshed once. On Windows, call "
    "dashboard.refresh_with_desktop() after adding everything; or open the .pbip, click "
    "Home > Refresh, then save. The data is cached from then on."
)

# Where Power BI Desktop is usually installed: the downloaded (MSI) version,
# then the Microsoft Store app's launcher.
_DESKTOP_CANDIDATES = (
    os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Microsoft Power BI Desktop", "bin", "PBIDesktop.exe"),
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WindowsApps", "PBIDesktopStore.exe"),
)


def _find_power_bi_desktop(path=None):
    """Return the Power BI Desktop executable to launch, or raise FileNotFoundError."""
    if path is not None:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"Power BI Desktop wasn't found at {path}")
        return path
    for candidate in _DESKTOP_CANDIDATES:
        if os.path.isfile(candidate):
            return candidate
    raise FileNotFoundError(
        "Power BI Desktop wasn't found. Install it (Microsoft Store or "
        "https://www.microsoft.com/power-platform/products/power-bi/desktop) "
        "or pass pbi_desktop_path=."
    )


def _copy_resource_tree(source, destination):
    """Copy a package resource folder to ``destination``.

    ``importlib.resources.as_file()`` only accepts folders from Python 3.12,
    so walk the Traversable instead. This also works when the package is
    installed as a zip file.
    """
    os.makedirs(destination)
    for item in source.iterdir():
        target = os.path.join(destination, item.name)
        if item.is_dir():
            _copy_resource_tree(item, target)
        else:
            with open(target, "wb") as file:
                file.write(item.read_bytes())


def _parse_tmdl_measures(path):
    """Return the measures defined in one TMDL table file.

    A measure starts at a ``measure <name> = ...`` line. Its expression is the
    rest of that line plus any lines indented deeper than its properties (or
    inside a ``` fence). ``///`` comment lines just before it are its
    description.
    """
    # pylint: disable=too-many-branches, too-many-locals
    with open(path, "r", encoding="utf-8") as file:
        lines = file.read().splitlines()

    table_name = os.path.splitext(os.path.basename(path))[0]
    measures = []
    description = []
    current = None
    in_fence = False
    in_expression = False
    measure_depth = 0

    for line in lines:
        stripped = line.strip()
        depth = len(line) - len(line.lstrip("\t"))

        if current is not None:
            if in_fence:
                if stripped.endswith("```"):
                    in_fence = False
                    stripped = stripped[:-3].strip()
                if stripped:
                    current["expression"].append(stripped)
                continue
            if not stripped:
                continue
            if depth >= measure_depth + 2 and in_expression:
                current["expression"].append(stripped)
                continue
            if depth == measure_depth + 1:
                in_expression = False
                continue
            measures.append(current)
            current = None

        if depth == 0 and stripped.startswith("table "):
            table_name = unquote_tmdl_name(stripped[len("table "):])
        elif stripped.startswith("///"):
            description.append(stripped.lstrip("/").strip())
        elif stripped.startswith("measure ") and "=" in stripped:
            name, expression = stripped[len("measure "):].split("=", 1)
            expression = expression.strip()
            in_fence = expression.startswith("```")
            if in_fence:
                expression = expression[3:].strip()
            current = {"name": unquote_tmdl_name(name),
                       "expression": [expression] if expression else [],
                       "table": table_name,
                       "description": " ".join(description)}
            description = []
            in_expression = True
            measure_depth = depth
        elif stripped:
            description = []

    if current is not None:
        measures.append(current)

    for measure in measures:
        measure["expression"] = " ".join(measure["expression"])
    return measures


class Dashboard:
    '''A python class used to model a Power BI dashboard project

    Notes
    -----
    - Avoid initiating a dashboard directly using `Dashboard(file_path)`, instead use `Dashboard.create(file_path)` or `Dashboard.load(file_path)`.
    - To create a new dashboard instance, use either `Dashboard.create(file_path)` to create a new dashboard or `Dashboard.load(file_path)` to load an existing dashboard.
    - Dashboards create with this package use the .pbip/.pbir format with TMDL enabled.
    - Publishing .pbip files can be complicated. For more details see the [publishing section](https://www.russellshean.com/powerbpy/dashboard_publishing.html) of the Power Bpy website.
    - Time intelligence and relationship autodetection are turned off by default.

    '''
    # pylint: disable=too-many-instance-attributes
    # pylint: disable=import-outside-toplevel

    def __init__(self,
                 file_path):
        '''A python class used to model a Power BI dashboard project
        '''

        # Define pages as a list of instances of the page class
        self.pages = []

        self.datasets = []

        # Attributes calculated from what the user provides
        # create a new logical id field
        # see this for explanation of what a UUID is: https://stackoverflow.com/a/534847
        self.report_logical_id = str(uuid.uuid4())
        self.sm_logical_id = str(uuid.uuid4())

        # The parent directory should be converted to a full path
        # Because Power BI gets weird with relative paths

        # Define file paths ------------------------------------------------------------------------------------
        # Outer level directory --------------------------------------------------------------------------------
        self.project_folder_path = os.path.abspath(os.path.expanduser(file_path))
        self.report_name = os.path.basename(self.project_folder_path)
        self.parent_dir = os.path.dirname(self.project_folder_path)

        self.pbip_file_path = os.path.join(self.project_folder_path, f'{self.report_name}.pbip')

        ## Report folder -----------------------------------------------------------------
        self.report_folder_path = os.path.join(self.project_folder_path, f'{self.report_name}.Report')
        self.platform_file_path = os.path.join(self.report_folder_path,  ".platform")
        self.pbir_file_path = os.path.join(self.report_folder_path, 'definition.pbir')

        self.registered_resources_folder = os.path.join(self.report_folder_path, "StaticResources/RegisteredResources")

        ### definition folder -------------------------------------------------------------------------------------
        self.report_definition_folder = os.path.join(self.report_folder_path, 'definition')

        self.report_json_path = os.path.join(self.report_definition_folder, "report.json")

        self.pages_folder = os.path.join(self.report_definition_folder, 'pages')
        self.pages_file_path = os.path.join(self.pages_folder, "pages.json")

        ## report_name.SemanticModel folder ----------------------------------------------------------------------------
        self.semantic_model_folder_path = os.path.join(self.project_folder_path, f'{self.report_name}.SemanticModel')
        self.sm_platform_file_path = os.path.join(self.semantic_model_folder_path, ".platform")

        self.sm_definition_folder = os.path.join(self.semantic_model_folder_path, "definition")

        self.model_path = os.path.join(self.sm_definition_folder, 'model.tmdl')
        self.temp_model_path = os.path.join(self.project_folder_path, 'model2.tmdl')

        self.diagram_layout_path = os.path.join(self.semantic_model_folder_path, 'diagramLayout.json')
        self.tables_folder = os.path.join(self.sm_definition_folder, 'tables')

        # Power BI Desktop's cache of the model's data, written when it saves
        # the project. It must match the model definition, so powerbpy deletes
        # it whenever it changes the model (see _invalidate_data_cache).
        self.data_cache_path = os.path.join(self.semantic_model_folder_path, '.pbi', 'cache.abf')

    @classmethod
    def create(cls, file_path):

        '''Create a new dashboard     
        Parameters
        ----------
        file_path : str       
            The path to the new dashboard. Pbip dashboards are stored as directories and the directory should not exist yet. The basename of the directory will also be the report name.

        Returns
        -------
        An instance of the dashboard class

        Notes
        -----
        - To create a new dashboard instance, use this function `Dashboard.create(dashboard_path)`.
        - To load an existing dashboard use `Dashboard.load(dashboard_path)` instead.  
           
        '''

        self = cls(file_path)

        # Start creating a new dashboard not just defining file paths ----------------------------
        # check to make sure parent directory exists
        if not os.path.exists(self.parent_dir):
            raise ValueError("The parent directory doesn't exist! Please create it and try again!")

        # make sure a report folder doesn't already exist
        if os.path.exists(self.project_folder_path):
            raise ValueError("Sorry a report with that name already exists! Please use a different report name or parent directory and try again")

        # Transfer all the blank dashboard files from the package resources ---------------------------------------------------
        _copy_resource_tree(resources.files("powerbpy.dashboard_resources"), self.project_folder_path)

        # Change file names -----------------------------------------------------------------------------------------------------
        os.rename(os.path.join(self.project_folder_path, "blank_template.Report"), self.report_folder_path)
        os.rename(os.path.join(self.project_folder_path, "blank_template.SemanticModel"), os.path.join(self.project_folder_path, f'{self.report_name}.SemanticModel'))
        os.rename(os.path.join(self.project_folder_path, "blank_template.pbip"), self.pbip_file_path)

        # Delete the first page so that we can create a new page one with the new_page() method
        default_first_page = os.path.join(self.project_folder_path,
                                          f'{self.report_name}.Report/definition/pages/915e09e5204515bccac2')

        shutil.rmtree(default_first_page)

        # Modify files --------------------------------------------------------------------
        ## top level -----------------------------------------------------------------------
        # .pbip file
        with open(self.pbip_file_path,'r', encoding="utf-8") as file:
            pbip_file = json.load(file)

        # modify the report path
        pbip_file["artifacts"][0]["report"]["path"] = f'{self.report_name}.Report'

        # write to file
        with open(self.pbip_file_path,'w', encoding="utf-8") as file:
            json.dump(pbip_file, file, indent = 2)

        ## report folder -----------------------------------------------------------------
        # .platform file
        with open(self.platform_file_path,'r', encoding="utf-8") as file:
            platform_file = json.load(file)

        # modify the display name
        platform_file["metadata"]["displayName"] = f'{self.report_name}'

        # update the unique UUID
        platform_file["config"]["logicalId"] = self.report_logical_id

        # write to file
        with open(self.platform_file_path,'w', encoding="utf-8") as file:
            json.dump(platform_file, file, indent = 2)

        #.pbir file
        with open(self.pbir_file_path,'r', encoding="utf-8") as file:
            pbir_file = json.load(file)

        # modify the display name
        pbir_file["datasetReference"]["byPath"]["path"] = f'../{self.report_name}.SemanticModel'

        # write to file
        with open(self.pbir_file_path,'w', encoding="utf-8") as file:
            json.dump(pbir_file, file, indent = 2)

        ### definition folder --------------------------------------------------------
        # pages.json
        with open(self.pages_file_path,'r', encoding="utf-8") as file:
            pages_file = json.load(file)

        pages_file["pageOrder"] = []
        pages_file["activePageName"] = "page1"

        # write to file
        with open(self.pages_file_path,'w', encoding="utf-8") as file:
            json.dump(pages_file, file, indent = 2)

        ## Semantic model folder ----------------------------------------------------------------
        # .platform file
        with open(self.sm_platform_file_path,'r', encoding="utf-8") as file:
            platform_file = json.load(file)

        # modify the display name
        platform_file["metadata"]["displayName"] = f'{self.report_name}'

        # update the unique UUID
        platform_file["config"]["logicalId"] = self.sm_logical_id

        # write to file
        with open(self.sm_platform_file_path,'w', encoding="utf-8") as file:
            json.dump(platform_file, file, indent = 2)

        print(f"Created {self.pbip_file_path}\n{_REFRESH_HINT}")

        return self


    @classmethod
    def load(cls,
             file_path):

        '''Load an existing dashboard

        Parameters
        ----------
        file_path : str        
            The file path of the dashboard that you want to load. The dashboard should already exist.

        Returns
        -------
        An instance of the Dashboard class.

        Notes
        -----
        - To load an existing dashboard, use this function `Dashboard.load(dashboard_path)`.
        - To create a new dashboard use `Dashboard.create(dashboard_path)`.
        '''

        self = cls(file_path)

        # check to make sure that the dashboard seems to be an actual Power BI dashboard
        for path in [self.report_folder_path,
                     self.semantic_model_folder_path,
                     self.pbip_file_path]:
            if not os.path.exists(path):
                raise ValueError("path doesn't exist! Confirm that the file path you provided is to a valid Power BI project folder")

        return self


    def _invalidate_data_cache(self):
        '''Delete Power BI Desktop's data cache after the model changes.

        A cache.abf written for an older model can stop Power BI Desktop from
        opening the project, so every powerbpy method that changes the
        semantic model calls this. Desktop then opens the project without
        data until it is refreshed again (for example with
        `Dashboard.refresh_with_desktop()`).
        '''
        if os.path.exists(self.data_cache_path):
            os.remove(self.data_cache_path)

    def refresh_with_desktop(self,
                             *,
                             pbi_desktop_path = None,
                             timeout = 600):

        '''Load the dashboard's data in Power BI Desktop and cache it, so the report opens with data

        Parameters
        ----------
        pbi_desktop_path : str
            Optional path to PBIDesktop.exe. By default the Microsoft Store version and then the downloaded version are tried.
        timeout : int
            Seconds to wait for Power BI Desktop to open, refresh and save before giving up. Defaults to 600.

        Returns
        -------
        str
            The path of the data cache that was written (`<report>.SemanticModel/.pbi/cache.abf`).

        Notes
        -----
        - A .pbip project stores only the model's definition. Its data lives in a cache file that only Power BI Desktop can write, when it saves the project after a refresh. Without it, Desktop opens the report with empty visuals and the message "Some of the tables have incomplete or no data".
        - This method copies the project to a temporary folder, opens the copy in Power BI Desktop, refreshes every table, saves, and closes that Desktop window. Only the cache file is copied back, so your project's files are left exactly as powerbpy wrote them. Other Power BI Desktop windows you have open are not touched.
        - Call it after you've added all your datasets and measures: powerbpy deletes the cache whenever it changes the model, because a cache that doesn't match the model can stop Desktop from opening the project.
        - Windows only. Needs Power BI Desktop and the SqlServer PowerShell module (`Install-Module SqlServer -Scope CurrentUser` in PowerShell). A Power BI Desktop window appears for a minute or two while it runs.
        - Desktop's own `.gitignore` (copied into every new dashboard) keeps the cache out of git. To share a report that opens with data, share the folder including `.pbi/cache.abf`.
        '''

        if sys.platform != "win32":
            raise OSError("refresh_with_desktop() needs Windows, because it runs Power BI Desktop.")

        desktop = _find_power_bi_desktop(pbi_desktop_path)
        # Windows PowerShell's fixed location (it ships with every Windows);
        # fall back to the PATH lookup Windows does for a bare name.
        powershell = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                                  "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        if not os.path.isfile(powershell):
            powershell = "powershell.exe"
        script = resources.files("powerbpy").joinpath("desktop_resources/refresh_and_save.ps1")

        with tempfile.TemporaryDirectory(prefix="powerbpy-refresh-", ignore_cleanup_errors=True) as temp_dir:
            # TEMP can be an 8.3 short path (C:\Users\RUNNER~1\... on GitHub's
            # runners). Desktop expands it, decides the project's files are
            # "outside the Project directory" and refuses to save, so give it
            # the long path.
            copy_folder = os.path.join(os.path.realpath(temp_dir), self.report_name)
            shutil.copytree(self.project_folder_path, copy_folder, ignore=shutil.ignore_patterns("cache.abf"))
            copy_pbip = os.path.join(copy_folder, f"{self.report_name}.pbip")
            copy_cache = os.path.join(copy_folder, f"{self.report_name}.SemanticModel", ".pbi", "cache.abf")

            with resources.as_file(script) as script_path:
                result = subprocess.run(
                    [powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                     "-File", str(script_path), "-PbipPath", copy_pbip, "-PbiExe", desktop,
                     "-TimeoutSeconds", str(int(timeout))],
                    capture_output=True, text=True, timeout=int(timeout) + 120, check=False)

            if result.returncode != 0 or not os.path.isfile(copy_cache):
                progress = result.stdout.strip()[-1500:]
                reason = result.stderr.strip()[-1500:]
                raise RuntimeError(f"Power BI Desktop couldn't refresh and save the dashboard: {reason}\n"
                                   f"Steps completed:\n{progress}")

            os.makedirs(os.path.dirname(self.data_cache_path), exist_ok=True)
            shutil.copyfile(copy_cache, self.data_cache_path)

        print(f"Saved Power BI Desktop's data cache to {self.data_cache_path}")
        return self.data_cache_path

    def new_page(self,
                 page_name,
                 title = None,
                 subtitle = None,
                 display_option = 'FitToPage'):

        '''Create a new page

        Parameters
        ----------
        page_name : str
            The display name for the page you just created. This is different from the page_id which is only used internally.
        title : str
            Title to put at the top of the page. This under the hood calls the `add_text_box()` function. If you would like more control over the title's appearance use that function instead.
        subtitle : str
            Subtitle to put at the top of the page. This under the hood calls the `add_text_box()` function. If you would like more control over the title's appearance use that function instead.
        display_option : str
            Default way to display the page for end users.  (To view these option in Power BI Desktop see View -> Page View options). Possible options: FitToPage, FitToWidth, ActualSize

        Returns
        -------
        new_page_id : str
            The unique id for the page you just created. If you used this function it will be in the format page1, page2, page3, page4, etc. If you manually create a page it will be a randomly generated UUID. To find a page's page id, consult the report > definition> pages > page.json file and look in the page order list.

        Notes
        ----
        The title and subtitle arguments make a best guess about the best font and position for the text boxes that make up the title and subtitle. These arguments are optional, so if you don't want a title or subtitle, just leave the argument blank. If you want the title to have a different font, style, position, etc from the default use the `add_text_box()` function.
        Here's the code to create a new (mostly blank) page:

        ```python
            my_dashboard.new_page(page_name = "Bee Colonies",
                       title= "The bees are in trouble!",
                       subtitle = "We're losing bee colonies")
        ```

        Here's what the new page looks like in Power BI Desktop
        ![New Page Example](https://github.com/Russell-Shean/powerbpy/raw/main/docs/assets/images/new_page_example.png?raw=true "Example Page")
        '''
        # Local import avoids circular import at module load
        from powerbpy.page import _Page

        # Assign a page_id based on the number of current pages

        # determine number of pages
        with open(self.pages_file_path,'r', encoding="utf-8") as file:
            pages_list = json.load(file)

        # determine number of pages
        n_pages = len(pages_list["pageOrder"])

        # create a new page id based on existing number of pages
        page_id = f"page{n_pages + 1}"

        # add the new page id to the pageOrder list
        pages_list["pageOrder"].append(page_id)

        # write to file
        with open(self.pages_file_path,'w', encoding="utf-8") as file:
            json.dump(pages_list, file, indent = 2)

        # Create a new instance of a page
        page = _Page(self,
                 page_id=page_id)
        os.makedirs(page.page_folder, exist_ok=True)

        # create a new json file for the new page
        page_json = {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/1.2.0/schema.json",
                      "name": page_id,
                      "displayName": page_name,
                      "displayOption": display_option,
                      "height": 720,
                      "width": 1280,
                      "objects":{}}

        # write to file
        with open(page.page_json_path, "w", encoding="utf-8") as file:
            json.dump(page_json, file, indent = 2)

        # Add title and subtitle if requested
        if title is not None:
            page.add_text_box(text = title,
                            visual_id= f"{page.page_id}_title",
                 height=68,
                   width=545,
                     x_position = 394,
                     y_position = 44)

        if subtitle is not None:
            page.add_text_box(text = subtitle,
                              visual_id= f"{page.page_id}_subtitle",
                 height=38,
                   width=300,
                     x_position = 500,
                     y_position = 93,
                     font_size = 14)

        self.pages.append(page)
        return page

    def load_page(self,
                  page_id):
        '''Load an existing page

        Parameters
        ----------
        page_id : str        
            The page_id of the page you'd like to load.

        Returns
        -------
        _Page : class
            This returns an instance of the Page class corresponding to the page you just loaded.

        Notes
        ----
        You should use this function to load an existing page from a Power BI report as an instance of the Page class. This lets you call Page methods such as those that add visuals.
        To list all page ids you can use `Dashboard.list_pages()`. You can also check the .pbip folder structure to find the page ids.
        '''
        # Local import avoids circular import at module load
        from powerbpy.page import _Page

        if page_id not in self.list_pages() or not os.path.isdir(os.path.join(self.pages_folder, page_id)):
            raise ValueError(f"There is no page with the page_id {page_id!r}. Use Dashboard.list_pages() to see the page ids.")

        page = _Page(self,
                    page_id=page_id)

        self.pages.append(page)
        return page

    def _register_resource(self, source_path, resource_type):
        '''Copy a file into StaticResources/RegisteredResources and list it in report.json.

        The file is registered only once, however many times it is used.
        Returns the file's name inside the report.
        '''
        name = os.path.basename(source_path)
        os.makedirs(self.registered_resources_folder, exist_ok=True)
        shutil.copy(source_path, os.path.join(self.registered_resources_folder, name))

        with open(self.report_json_path, 'r', encoding="utf-8") as file:
            report_json = json.load(file)

        for package in report_json["resourcePackages"]:
            if package["name"] == "RegisteredResources":
                if name not in {item.get("name") for item in package.get("items", [])}:
                    package.setdefault("items", []).append({"name": name, "path": name, "type": resource_type})
                break
        else:
            report_json["resourcePackages"].append({
                "name": "RegisteredResources",
                "type": "RegisteredResources",
                "items": [{"name": name, "path": name, "type": resource_type}],
            })

        with open(self.report_json_path, 'w', encoding="utf-8") as file:
            json.dump(report_json, file, indent=2)

        return name

    def list_pages(self):

        '''List all pages associated with a dashboard

        Parameters
        ----------
        None

        Returns
        -------
        pages : list
            A list of all the page_ids in the dashboard

        Notes
        ----
        Use this function to get a list of all the page_ids associated with a dashboard. The list of page_ids is determined from reading the `.Report` > `definition` > `pages` > `pages.json` file.
        In general you can assume that page_ids listed in the page.json match the folder names for each page.
        '''

        with open(self.pages_file_path,'r', encoding="utf-8") as file:
            pages_file = json.load(file)

        return pages_file["pageOrder"]

    def add_tmdl(self,
                 data_path = None,
                 add_default_datetable = True):

        '''Add a locally stored TMDL file to the dashboard

        Parameters
        ----------
        data_path : str
            The path where the tmdl file is stored.
        add_default_datetable : bool
            Do you want the  built in TMDL file containing a variety of date combinations? This will allow you to create your own date hierarchies instead of using time intelligence.

        Notes
        -----
        - TMDL is a data storage format automatically created by Power BI consisting of a table and column definitions and the M code used to generate the dataset.
        - In practice this means that you can copy datasets between dashboards. You can use this function to automatically copy the TMDL files at scale
        - Potential pitfalls: M needs full paths to load data. If the new dashboard doesn't have access to the same data as the old dashboard, the data copying may fail.
        '''

        from powerbpy.dataset_tmdl import _Tmdl

        tmdl = _Tmdl(self,
                    data_path,
                    add_default_datetable)

        self.datasets.append(tmdl)
        return tmdl

    def add_local_csv(self,
                      data_path,
                      encoding="utf-8"):

        '''Add a locally stored CSV file to a dashboard

        Parameters
        ----------
        data_path : str       
            The path where the csv file is stored. Can be a relative path. The M code requires a full path, but this python function will help you resolve any valid relative paths to an absolute path.
        encoding : str
            The file's text encoding. Defaults to "utf-8". Use "cp1252" for files saved by older Windows programs (for example Excel's plain "CSV" option). Power BI is told to read the file with the same encoding, so accented characters come through correctly.

        Returns
        -------
        dataset : class
            An instance of the internal _LocalCsv dataset class

        Notes
        -----
        This function creates custom M code and is therefore more picky than pandas or Power BI Desktop.
        The csv file should probably not have row numbers. (Any column without a column name will be renamed to "probably_an_index_column").
        NA values must display as "NA" or "null" not as N/A.
        If the data is malformed in Power BI, try cleaning it first in python and then rerunning this function.

        This function creates a new TMDL file defining the dataset in TMDL format and also in M code.
        The DiagramLayout and Model.tmdl files are updated to include references to the new dataset.
        '''

        from powerbpy.dataset_csv import _LocalCsv

        dataset = _LocalCsv(self,
                           data_path,
                           encoding=encoding)

        self.datasets.append(dataset)
        return dataset

    # pylint: disable=too-many-arguments
    def add_blob_csv(self,
                *,
                 data_path,
                 account_url,
                 blob_name,
                 tenant_id = None,
                 use_saved_storage_key = False,
                 sas_url = None,
                 storage_account_key = None,
                 warnings = True):

        '''Add a csv file stored in a ADLS blob container to a dashboard

        Parameters
        ----------
        account_url : str        
            The url to your Azure storage account. It should be in the format of `https://<YOUR STORAGE ACCOUNT NAME>.blob.core.windows.net/`. You can find it in Azure Storage Explorer by clicking on the storage account and then looking at the blob endpoint field.       
        blob_name : str        
            The name of the blob container. In Azure Storage Explorer, click on the storage account, then all your blob containers will be listed under "Blob Containers". Use the "node display name" field.       
        data_path : str        
            The relative path to the file you want to load from the blob. It should be relative to `blob_name`.        
        tenant_id : str       
            The tenant id of the tenant where your storage account is stored. This field is only used with browser authentication. (The default).        
        use_saved_storage_key : bool       
            This optional argument tells python to look in your system's default credential manager for an Azure Storage Account token and prompt the user to add one if it's not there.       
                
            USE WITH CAUTION, storage account tokens give a significant number of permissions. Consider using SAS urls or interactive browser authentication for more limited permissions instead.       
        sas_url : str       
            A limited time single access url scoped to just the file you want to grant read access to. To generate one from Azure Storage Explorer, right click on the file you want and then choose "Get Shared Access Signature".       
        storage_account_key : str        
            It is not recommended to use this when running this function on a local computer. Hardcoding credentials into code is a potential security risk. On a local computer, please set use_saved_storage_key to true instead. It will store the key securely in your operating system's credential manger.      
                  
            You should only pass a storage account key to the function if you are running this code in a cloud environment such as databricks and using that cloud platform's secure secret manager. (Something like Github Secrets or Azure Key Vault).

        Returns
        -------
        None

        Notes
        -----
        You should never need to hard code credentials into your script. Use the use_saved_storage_key option or a key manager instead.

        This function creates custom M code and is therefore more picky than Pandas or Power BI Desktop.
        The csv file should probably not have row numbers. (Any column without a column name will be renamed to "probably_an_index_column").
        NA values must display as "NA" or "null" not as N/A.
        If the data is malformed in Power BI, try cleaning it first in python and then rerunning this function.

        This function creates a new TMDL file defining the dataset in TMDL format and also in M code.
        The DiagramLayout and Model.tmdl files are updated to include references to the new dataset.      
            
        If you get an error when trying to open the .pbip file try changing the compatibility version to 1567 in the `semanticmodel` > `definition` > `database.tmdl` file.

        Dashboards created with the `Dashboard.create()` function start with the compatibility version set to 1567, so you should only have this problem with manually created dashboards.
        I may eventually add an automatic fix for existing dashboards that you load with `Dashboard.load()`.
        '''

        from powerbpy.dataset_csv import _BlobCsv

        dataset = _BlobCsv(self,
                 data_path = data_path,
                 account_url = account_url,
                 blob_name = blob_name,
                 tenant_id = tenant_id,
                 use_saved_storage_key = use_saved_storage_key,
                 sas_url = sas_url,
                 storage_account_key = storage_account_key,
                 warnings = warnings)

        self.datasets.append(dataset)
        return dataset


    def get_measures_list(self,
                      export_type = 'markdown',
                      output_file_path = "",
                      starts_with = 'formatString:'):

        '''Return a list of DAX measures in the report
        Parameters
        ----------
        export_type : str
            Export type for the function result: export to a .xlsx file (parameter value 'xlsx'), to a .csv file (parameter value 'csv'), or output in markdown format without saving (parameter value 'markdown'')
        output_file_path : str
            The path for export (if the export_type value is specified as '.xlsx' or '.csv'). Example: "D:/PBI project/blank_template/", export result will be stored as "D:/PBI project/blank_template/blank_template - measures.xlsx""
        starts_with : str
            No longer used. Kept so existing code that passes it keeps working.

        Returns
        -------
        pandas.DataFrame
            One row per measure: the measure name, its definition, the table it belongs to, and the description (if available). The table is also exported or printed as set by export_type; "Measures not found" is printed when there are none.
        '''
        # starts_with is kept for backwards compatibility; the parser no longer needs it.
        del starts_with

        measures = []
        if os.path.isdir(self.tables_folder):
            for item in sorted(os.listdir(self.tables_folder)):
                if item.endswith('.tmdl'):
                    measures.extend(_parse_tmdl_measures(os.path.join(self.tables_folder, item)))

        df = pd.DataFrame(measures, columns=["name", "expression", "table", "description"])

        if df.empty:
            print("Measures not found")
            return df

        if export_type == 'xlsx':
            try:
                df.to_excel(f"{output_file_path}{self.report_name} - measures.xlsx")
            except ImportError as error:
                raise ImportError("Exporting to .xlsx needs openpyxl: pip install powerbpy[excel]") from error
            print("Export to .xlsx finished")

        elif export_type == 'csv':
            df.to_csv(f"{output_file_path}{self.report_name} - measures.csv")
            print("Export to .csv finished")

        elif export_type == 'markdown':
            try:
                print(df.to_markdown())
            except ImportError:
                # tabulate is optional: pip install powerbpy[markdown]
                print(df.to_string())
                print("(Install tabulate, or powerbpy[markdown], for a markdown table.)")

        return df
