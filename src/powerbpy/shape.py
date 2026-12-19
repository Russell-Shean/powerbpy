"""A class representing shapes added dashboards"""


from powerbpy._pbi_json import literal
from powerbpy.visual import _Visual


class _Shape(_Visual):
    """This class is for shapes such as arrows that you can add to a page"""

    # pylint: disable=too-few-public-methods
    # pylint: disable=too-many-locals
    # pylint: disable=too-many-arguments
    # pylint: disable=duplicate-code

    def __init__(self,
                 page,
                 *,
                         visual_id,
                         shape_type,
                            x_position,
                            y_position,
                            height,
                            width,
                            parent_group_id,
                            fill_color,
                            fill_color_alpha,
                           #background_color,
                            #background_color_alpha,
                            border_color,
                            border_width,
                            tab_order,
                            z_position,
                            shape_rotation_angle=0,
                            alt_text="A shape"):

        '''This function adds a new shape to a page in a power BI dashboard report.

        Parameters
        ----------
        visual_id: str
            Please choose a unique id to use to identify the shape. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        shape_type : str
            The type of shape you want to put on the page. For example an arrow would be "arrow".
        shape_rotation_angle : str
            The angle that you want to rotate the shape by. Defaults to 0, or no rotation.
        fill_color : str
            The hex code of the color that you want to use to fill the shape.
        fill_color_alpha : int
            The transparency of the fill color. Must be a whole integer between 1 and 100. Defaults to 0, (100% not transparent).
        border_width : int
        border_color : str
        alt_text : str
            Alternate text for the visualization can be provided as an argument. This is important for screen readers (accesibility) or if the visualization doesn't load properly.
        x_position : int
            The x coordinate of where you want to put the shape on the page. Origin is page's top left corner.
        y_position : int
            The y coordinate of where you want to put the shape on the page. Origin is page's top left corner.
        height : int
            Height of shape on the page
        width : int
            Width of shape on the page
        tab_order : int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        z_position : int
            The z index for the visual. (Larger number means more to the front, smaller number means more to the back). Defaults to 6000.
        parent_group_id : str
            This should be a valid id code for another Power BI visual. If supplied the current visual will be nested inside the parent group.
        '''

        self.page = page
        self.x_position = x_position

        super().__init__(page=page,
                  visual_id=visual_id,
                  height=height,
                  width=width,
                  x_position=self.x_position,
                  y_position=y_position,
                  fill_color=fill_color,
                  fill_color_alpha=fill_color_alpha,
                  border_color=border_color,
                  border_width=border_width,
                  z_position=z_position,
                  tab_order=tab_order,
                  parent_group_id=parent_group_id,
                  alt_text=alt_text,
               #   background_color=background_color,
                #  background_color_alpha=background_color_alpha
                )


        # Create the json that defines the visual --------------------------------------------------------------
        # Update the visual type
        self.visual_json["visual"]["visualType"] = "shape"

        # update schema
        self.visual_json["$schema"] = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.4.0/schema.json"

        ## objects
        self.set_object("shape", {"tileShape": shape_type})
        # Desktop stores the angle as a whole number (L), not a double (D)
        self.set_object("rotation", {"shapeAngle": literal(shape_rotation_angle, suffix="L")})

        self._save()
