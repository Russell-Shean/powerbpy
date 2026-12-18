'''This class is used to represent TMDL datasets that can be added to dashboards.
    You should never call this class directly, instead use the add_tmdl() method attached to the Dashboard class.
'''

import os
from importlib import resources

from powerbpy._helpers import unquote_tmdl_name
from powerbpy.data_set import _register_table


class _Tmdl:

    # pylint: disable=too-few-public-methods
    # pylint: disable=too-many-locals
    # pylint: disable=duplicate-code

    def __init__(self,
                 dashboard,
                 data_path = None,
                 add_default_datetable = True):

        '''Add a locally stored TMDL file to the dashboard

        Parameters
        ----------
        data_path: str
            The path where the tmdl file is stored.
        add_default_datetable: bool
            Do you want the TMDL file you add to be our team's custom date table? This will allow you to create your own date hierarchies instead of using time intelligence

        Notes
        -----
        - TMDL is a data storage format automatically created by power BI consisting of a table and column definitions and the M code used to generate the dataset.
        - In practice this means that you can copy datasets between dashboards. You can use this function to automatically copy the TMDL files at scale
        - Potential pitfalls: M needs full paths to load data. If the new dashboard doesn't have access to the same data as the old dashboard, the data copying may fail.

        '''


        self.dashboard = dashboard

        if data_path is not None and add_default_datetable is True:
            raise ValueError("If you are providing a path to a tmdl dataset, the add_default_datetable argument can't be set to True")

        if add_default_datetable and data_path is None:
            # Our team's default date table, shipped with the package
            source = resources.files("powerbpy.dashboard_resources.python_resources").joinpath("DateTable.tmdl")
            file_name = "DateTable.tmdl"
            content = source.read_text(encoding="utf-8")
        elif data_path is not None:
            file_name = os.path.basename(data_path)
            with open(data_path, encoding="utf-8") as file:
                content = file.read()
        else:
            raise ValueError("Provide a data_path to a .tmdl file, or set add_default_datetable=True")

        # The table name and lineage tag come from the file itself, so they
        # always match what Power BI will read.
        self.dataset_name, self.dataset_id = _read_table_header(content, file_name)

        # Copy (never move) the file into the model's tables folder
        os.makedirs(self.dashboard.tables_folder, exist_ok=True)
        tmdl_dataset_path = os.path.join(self.dashboard.tables_folder, file_name)
        with open(tmdl_dataset_path, "w", encoding="utf-8") as file:
            file.write(content)

        _register_table(self.dashboard, self.dataset_name, self.dataset_id)


def _read_table_header(content, file_name):
    """Return (table name, table lineageTag) from the text of a TMDL table file."""
    table_name = None
    lineage_tag = None
    for line in content.splitlines():
        depth = len(line) - len(line.lstrip("\t"))
        stripped = line.strip()
        if depth == 0 and stripped.startswith("table "):
            table_name = unquote_tmdl_name(stripped[len("table "):])
        elif table_name is not None and depth == 1 and stripped.startswith("lineageTag:"):
            lineage_tag = stripped.split(":", 1)[1].strip()
            break
        elif table_name is not None and depth == 1 and stripped:
            # lineageTag must be one of the table's own properties
            continue
    if table_name is None:
        raise ValueError(f"{file_name} doesn't start with a 'table <name>' line, so it isn't a TMDL table file")
    if lineage_tag is None:
        raise ValueError(f"{file_name} has no lineageTag for table {table_name!r}")
    return table_name, lineage_tag
