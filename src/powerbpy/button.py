""" A subset of the Visual class. This represents buttons"""

import os

from powerbpy._pbi_json import DEFAULT_SELECTOR, theme_color
from powerbpy.visual import _Visual


class _Button(_Visual):
    """ A subset of the Visual class. This represents buttons"""

    # pylint: disable=too-few-public-methods
    # pylint: disable=too-many-locals
    # pylint: disable=too-many-arguments
    # pylint: disable=duplicate-code

    def __init__(self,
                 page,
                 *,
                 label,
                 visual_id,
                 height,
                 width,
                 x_position,
                 y_position,
                 z_position = 6000,
                 tab_order=-1001,
                 background_color="#3086C3",
                 background_color_alpha=0,
                 url_link = None,
                 page_navigation_link = None,
                 parent_group_id = None,
                 alt_text = "A button"
                 ):

        '''Add a button to a page

        Parameters
        ----------
        label : str
            The text you want to display inside the button
        button_id: str
            Please choose a unique id to use to identify the button. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        height: int
            Height of text box on the page
        width: int
            Width of text box on the page
        x_position: int
            The x coordinate of where you want to put the text box on the page. Origin is page's top left corner.
        y_position: int
            The y coordinate of where you want to put the text box on the page. Origin is page's top left corner.
        z_position: int
            The z index for the visual. (Larger number means more to the front, smaller number means more to the back). Defaults to 6000
        tab_order: int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        background_color: str
            Hex code for the background (fill) color you'd like to use for the button. Defaults to blue (#3086C3)
        background_color_alpha: int
            The transparency of the fill color. Must be a whole integer between 1 and 100. Defaults to 0 (100% not transparent)
        url_link: str
            Optional argument. If provided, the button will navigate to this URL. Should be a full, not relative url
        page_navigation_link: str
            Optional argument. If provided the button will navigate to this page in the report. Must be a valid page_id already present in the report.

        Notes
        -----
        This function creates a new button on a page.
        '''



        super().__init__(page=page,
                  visual_id=visual_id,
                  height=height,
                  width=width,
                  x_position=x_position,
                  y_position=y_position,
                  z_position=z_position,
                  tab_order=tab_order,
                  parent_group_id=parent_group_id,
                  alt_text=alt_text,
                  background_color=background_color,
                  background_color_alpha=background_color_alpha
                 )



        # make sure they're not trying to make the button do two things at once
        if page_navigation_link is not None and url_link is not None:
            raise ValueError("Sorry you can only supply a url_link OR a page_navigation_link not both. Decide what you want the button to do and try again")

        if page_navigation_link is not None:
            # make sure the page id used for the page navigation link is a valid page id
            if os.path.isdir(os.path.join(self.dashboard.pages_folder, page_navigation_link)) is not True:
                raise ValueError("Sorry the page you are trying to link the button to doesn't exist yet. Please confirm the page id or create a new page using the add_new_page() function")

        # Update the visual type
        self.visual_json["visual"]["visualType"] = "actionButton"

        self.set_object("icon", {"shapeType": "blank"}, selector=DEFAULT_SELECTOR)
        self.set_object("outline", {"show": False})

        # The label: Desktop writes "show" and the text as two entries
        self.set_object("text", {"show": True})
        self.set_object("text", {"text": label, "fontColor": theme_color(0), "bold": True},
                        selector=DEFAULT_SELECTOR, append=True)

        self.set_object("title", {"text": "DOWNLOAD"}, container=True)
        self.visual_json["howCreated"] = "InsertVisualButton"

        # What the button does when clicked
        if url_link is not None:
            self.set_object("visualLink", {"show": True, "type": "WebUrl", "webUrl": url_link}, container=True)
        if page_navigation_link is not None:
            self.set_object("visualLink", {"show": True, "type": "PageNavigation",
                                           "navigationSection": page_navigation_link}, container=True)

        self._save()
