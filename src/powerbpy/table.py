"""A class representing table visuals"""


from powerbpy._pbi_json import column_projection
from powerbpy.visual import _Visual


class _Table(_Visual):
    """A class representing table visuals"""

    # pylint: disable=too-few-public-methods
    # pylint: disable=too-many-locals
    # pylint: disable=too-many-arguments
    # pylint: disable=duplicate-code

    def __init__(self,
                 page,
                 *,
                       visual_id,
                            data_source,
                            variables,
                            x_position,
                            y_position,
                            height,
                            width,
                            add_totals_row = False,
                            table_title = None,
                            table_title_font_size=None,
                            column_widths = None,
                            tab_order = -1001,
                            z_position = 6000,
                            alt_text="A table",
                            parent_group_id=None,
                            background_color="#FFFFFF",
                            background_color_alpha=None):

        '''This function adds a new table to a page in a power BI dashboard report.
        Parameters
        ----------
        visual_id: str
            Please choose a unique id to use to identify the table. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        data_source: str
            The name of the dataset you want to use to display in the table. This corresponds to the dataset_name field in the add data functions. You must have already loaded the data to the dashboard.
        variables: list
            The variables from the table that you want to include
        table_title: str
            Optional. Give your table an informative title!:D
        table_title_font_size: int      
            Optional. The font size of the table's title. Should be a valid font size number. 
        column_widths: dict
            Optional. Provide the width of columns. Provide the widths as a dictionary with column names as keys and widths as values.
        x_position: int
            The x coordinate of where you want to put the table on the page. Origin is page's top left corner.
        y_position: int
            The y coordinate of where you want to put the table on the page. Origin is page's top left corner.
        height: int
            Height of table on the page
        width: int
            Width of table on the page
        tab_order: int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        z_position: int
            The z index for the visual. (Larger number means more to the front, smaller number means more to the back). Defaults to 6000

        '''


        self.page = page
        self.x_position = x_position

        super().__init__(page=page,
                  visual_id=visual_id,
                  visual_title=table_title,
                  visual_title_font_size=table_title_font_size,
                  height=height,
                  width=width,
                  x_position=self.x_position,
                  y_position=y_position,
                  z_position=z_position,
                  tab_order=tab_order,
                  parent_group_id=parent_group_id,
                  alt_text=alt_text,
                  background_color=background_color,
                  background_color_alpha=background_color_alpha)

        # define the json for the new chart

        # Create the json that defines the visual --------------------------------------------------------------
        # Update the visual type
        self.visual_json["visual"]["visualType"] =  "tableEx"
        self.visual_json["$schema"] = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.3.0/schema.json"

        ## query -----
        # One column of the table per variable
        self.set_query({"Values": [column_projection(data_source, variable) for variable in variables]})

        self.visual_json["visual"]["objects"]["columnWidth"] = []
        self.set_object("total", {"totals": add_totals_row is True})

        if column_widths:
            for col_name, col_width in column_widths.items():
                if col_name not in variables:
                    raise ValueError(f"column_widths has {col_name!r}, which is not in variables")
                self.set_object("columnWidth", {"value": col_width},
                                selector={"metadata": f"{data_source}.{col_name}"}, append=True)

        self._save()
