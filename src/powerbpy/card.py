'''This class is used to represent cards that can be added to pages.
    You should never call this class directly, instead use the add_card() method attached to the _Page class.
    See add_card() for more details.
'''



from powerbpy._helpers import check_color
from powerbpy._pbi_json import measure, projection, solid_color
from powerbpy.visual import _Visual


class _Card(_Visual):
    """A generic class for cards"""

    # pylint: disable=too-few-public-methods
    # pylint: disable=too-many-locals
    # pylint: disable=too-many-arguments
    # pylint: disable=duplicate-code

    def __init__(self,
                 page,
                 *,
                 data_source,
             measure_name,
             visual_id,
             height,
             width,
             x_position,
             y_position,
             z_position,
             tab_order,
             visual_title,
             font_weight,
             font_size,
             font_color,
             background_color,
             background_color_alpha,
             parent_group_id,
             alt_text):

        '''Add a card to a page

        Parameters
        ----------
        data_source: str
            This is the name of the dataset that you want to use to populate the card with
        measure_name: str
            This is the name of the measure (or variable) name you want to use to populate the card with
        visual_id: str
            Please choose a unique id to use to identify the card. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        height: int
            Height of card on the page
        width: int
            Width of card on the page
        x_position: int
            The x coordinate of where you want to put the card on the page. Origin is page's top left corner.
        y_position: int
            The y coordinate of where you want to put the card on the page. Origin is page's top left corner.
        z_position: int
            The z index for the visual. (Larger number means more to the front, smaller number means more to the back). Defaults to 6000
        tab_order: int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        visual_title: int
            An optional title to add to the card.
        font_weight: str
            This is an option to change the font's weight. Defaults to bold. Available options include: ["bold"]
        font_size: int
            The font size in pts. Must be a whole integer. Defaults to 32 pt
        font_color: str
            Hex code for the font color you'd like to use. Defaults to black (#000000)
        background_color: str
            Hex code for the background color of the card. Defaults to None (transparent)
        parent_group_id: str
            This should be a valid id code for another power BI visual. If supplied the current visual will be nested inside the parent group.

        Notes
        -----
        This function creates a new card on a page.
        '''


        check_color("font_color", font_color)

        super().__init__(page=page,
                  visual_id=visual_id,
                  visual_title=visual_title,
                  height=height,
                  width=width,
                  x_position=x_position,
                  y_position=y_position,
                  z_position=z_position,
                  tab_order=tab_order,
                  background_color=background_color,
                  background_color_alpha=background_color_alpha,
                  parent_group_id=parent_group_id,
                  alt_text=alt_text)

        # Update the visual type
        self.visual_json["visual"]["visualType"] = "card"

        # The measure the card shows
        self.set_query({"Values": [projection(measure(data_source, measure_name),
                                              f"{data_source}.{measure_name}", measure_name)]},
                       sort_definition={"isDefaultSort": True})

        self.set_object("categoryLabels", {"show": False})
        self.set_object("labels", {"fontSize": font_size,
                                   "fontFamily": "'Segoe UI', wf_segoe-ui_normal, helvetica, arial, sans-serif",
                                   font_weight: True,
                                   "color": solid_color(font_color)})
        self.set_object("visualHeader", {"show": False}, container=True)

        # Write out the new json
        self._save()
