"""A class representing Sankey chart visuals"""

from powerbpy._helpers import check_colors
from powerbpy._pbi_json import (
    EQUAL,
    aggregation,
    column,
    column_projection,
    comparison,
    literal_value,
    projection,
    solid_color,
    theme_color,
)
from powerbpy.visual import _Visual

# Microsoft's Sankey chart: a custom visual that ships with Power BI.
SANKEY_VISUAL_TYPE = "sankey02300D1BE6F5427989F3DE31CCA9E0F32020"


class _SankeyChart(_Visual):
    """A class representing Sankey chart visuals.

    Don't create it directly: use ``_Page.add_sankey_chart()``, which
    documents the arguments.
    """

    # pylint: disable=too-few-public-methods
    # pylint: disable=too-many-locals
    # pylint: disable=too-many-arguments
    # pylint: disable=duplicate-code

    def __init__(self,
                 page,
                 *,
                 visual_id,
                 data_source,
                 starting_var,
                 starting_var_values,
                 ending_var,
                 ending_var_values,
                 values_from_var,
                 x_position,
                 y_position,
                 height,
                 width,
                 visual_title,
                 link_colors,
                 parent_group_id,
                 background_color,
                 background_color_alpha,
                 visual_title_font_size,
                 tab_order,
                 z_position,
                 alt_text="A Sankey chart"):

        if link_colors:
            check_colors("link_colors", link_colors)
            if len(link_colors) != len(starting_var_values) * len(ending_var_values):
                raise ValueError('If provided the number of link colors must be equal to the number of links')

        super().__init__(page=page,
                         visual_id=visual_id,
                         visual_title=visual_title,
                         visual_title_font_size=visual_title_font_size,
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

        self.visual_json["visual"]["visualType"] = SANKEY_VISUAL_TYPE
        self.visual_json["$schema"] = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.3.0/schema.json"

        # Fields: left nodes, right nodes, and the link widths (count of values_from_var)
        self.set_query({
            "Source": [column_projection(data_source, starting_var)],
            "Destination": [column_projection(data_source, ending_var)],
            "Weight": [projection(aggregation(data_source, values_from_var, "CountNonNull"),
                                  f"CountNonNull({data_source}.{values_from_var})",
                                  f"Count of {values_from_var}")],
        })

        # Formatting. Property names are from the visual's capabilities.json:
        # https://github.com/microsoft/powerbi-visuals-sankey
        self.set_object("linkLabels", {"show": False})
        self.visual_json["visual"]["objects"]["links"] = []
        self.set_object("cyclesLinks", {"drawCycles": 0, "selfLinksWeight": False})
        self.set_object("scaleSettings", {"provideMinHeight": True, "lnScale": True})
        self.set_object("nodes", {"nodesWidth": 10})

        # One colour per link. The visual draws a link only when the data has
        # rows for that pair; these entries only choose the link's colour.
        # They don't change which nodes are drawn or their order (the visual
        # lays nodes out itself; see CLAUDE_PLAN.md issue 35).
        pairs = [(left, right) for left in starting_var_values for right in ending_var_values]
        if link_colors:
            colors = [solid_color(color) for color in link_colors]
        else:
            # Default: every link leaving the same left node gets the same
            # theme colour (theme colours 2, 3, 4 ... in starting_var_values order).
            colors = [theme_color(starting_var_values.index(left) + 2, 0.4) for left, _ in pairs]

        for (left, right), color in zip(pairs, colors):
            self.set_object("links", {"fill": color}, append=True, selector={"data": [
                {"scopeId": comparison(EQUAL, column(data_source, starting_var), literal_value(left))},
                {"scopeId": comparison(EQUAL, column(data_source, ending_var), literal_value(right))},
            ]})

        # Write out the new json
        self._save()
