"""A generic class for slicers"""


from powerbpy._pbi_json import column_projection, literal_value
from powerbpy.visual import _Visual


class _Slicer(_Visual):
    """A generic class for slicers"""

    # pylint: disable=too-few-public-methods
    # pylint: disable=too-many-locals
    # pylint: disable=too-many-arguments
    # pylint: disable=duplicate-code

    def __init__(self,
                page,
                *,
                data_source,
               column_name,
               visual_id,
               height,
               width,
               x_position,
               y_position,
               z_position,
               tab_order,
               visual_title,
               #text_align,
               #font_weight,
               #font_size,
               #font_color,
               background_color,
               background_color_alpha,
               parent_group_id,
               alt_text = "A slicer",
               default_value = None):

        '''Add a slicer to a page

        Parameters
        ----------
        data_source: str
            This is the name of the dataset that you want to use to populate the slicer with
        column_name: str
            This is the name of the measure (or variable) name you want to use to populate the slicer with
        visual_id: str
            Please choose a unique id to use to identify the slicer. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        height: int
            Height of slicer on the page
        width: int
            Width of slicer on the page
        x_position: int
            The x coordinate of where you want to put the slicer on the page. Origin is page's top left corner.
        y_position: int
            The y coordinate of where you want to put the slicer on the page. Origin is page's top left corner.
        z_position: int
            The z index for the visual. (Larger number means more to the front, smaller number means more to the back). Defaults to 6000
        tab_order: int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        visual_title: str
            An optional title to add to the slicer.
        text_align: str
            How would you like the text aligned (available options: "left", "right", "center")
        font_weight: str
            This is an option to change the font's weight. Defaults to bold. Available options include: ["bold"]
        font_size: int
            The font size in pts. Must be a whole integer. Defaults to 32 pt
        font_color: str
            Hex code for the font color you'd like to use. Defaults to black (#000000)
        background_color: str
            Hex code for the background color of the slicer. Defaults to None (transparent)
        parent_group_id: str
            This should be a valid id code for another power BI visual. If supplied the current visual will be nested inside the parent group.
        default_value: str
            Optional. A value from column_name that the slicer starts with selected. Defaults to None: nothing is selected, so the report opens showing all data.

        Notes
        ------
        This function creates a new slicer on a page.
        '''


        super().__init__(page=page,
                  visual_id=visual_id,
                  visual_title=visual_title,

                  height=height,
                  width=width,
                  x_position=x_position,
                  y_position=y_position,

                  z_position=z_position,
                  tab_order=tab_order,
                  parent_group_id=parent_group_id,
                  alt_text=alt_text,
                  background_color=background_color,
                  background_color_alpha=background_color_alpha)


        # Update the visual type
        self.visual_json["visual"]["visualType"] = "slicer"

        # The column whose values the slicer lists
        self.set_query({"Values": [column_projection(data_source, column_name, active=True)]})

        self.set_object("data", {"mode": "Basic"})
        general = self.set_object("general", {"orientation": 1})

        # A value selected when the report opens
        if default_value is not None:
            general["properties"]["filter"] = {
                "filter": {
                    "Version": 2,
                    "From": [{"Name": "w", "Entity": data_source, "Type": 0}],
                    "Where": [{
                        "Condition": {
                            "In": {
                                "Expressions": [{
                                    "Column": {
                                        "Expression": {"SourceRef": {"Source": "w"}},
                                        "Property": column_name,
                                    }
                                }],
                                "Values": [[literal_value(default_value)]],
                            }
                        }
                    }],
                }
            }

        self.set_object("selection", {"singleSelect": False, "strictSingleSelect": True})

        self._save()
