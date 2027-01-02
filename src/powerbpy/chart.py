'''This class is used to represent charts that can be added to pages.
    You should never call this class directly, instead use the add_cchart() method attached to the _Page class.
    See add_chart() for more details.
'''



from powerbpy._helpers import check_color
from powerbpy._pbi_json import (
    AGGREGATION_FUNCTIONS,
    EQUAL,
    aggregation,
    column,
    column_projection,
    comparison,
    literal,
    literal_value,
    projection,
    solid_color,
)
from powerbpy.visual import _Visual

# Legend positions, from Microsoft's report theme schema (reportThemeSchema-2.161,
# legend.position) and checked in Desktop (tools/pbipgen/recordings/line_chart,
# step 09 wrote 'BottomRight'). "Top" is top left, Desktop's default; "Left" is
# left top; "Right" is right top; "Bottom" is bottom left.
LEGEND_POSITIONS = ("Top", "TopCenter", "TopRight", "Bottom", "BottomCenter", "BottomRight",
                    "Left", "LeftCenter", "Right", "RightCenter")

# Markers live in the lineStyles object (recorded: Desktop wrote
# lineStyles.showMarker = true, line_chart step 11). Shapes and the chart types
# that have lineStyles are from the report theme schema (2.161).
MARKER_SHAPES = ("circle", "square", "diamond", "triangle", "x", "shortDash", "longDash", "plus")
# Data label positions, from the report theme schema (2.161, labels.labelPosition).
# Line charts use Auto, Above and Under; column and bar charts use the Inside*
# and OutsideEnd positions.
LABEL_POSITIONS = ("Auto", "Above", "Under", "InsideEnd", "OutsideEnd", "InsideCenter", "InsideBase")
# Display units: names to Power BI's values (labels.labelDisplayUnits in the
# report theme schema). Recorded: Thousands is written as 1000D (line_chart step 15).
# The y axis range is written the same way: valueAxis.start = 0D, end = 5000D (step 21),
# and so are font sizes: X-axis text size 14 is categoryAxis.fontSize = 14D (step 23).
DISPLAY_UNITS = {"Auto": 0, "None": 1, "Thousands": 1000, "Millions": 1000000,
                 "Billions": 1000000000, "Trillions": 1000000000000}
# Line settings, also in lineStyles (recorded: Width 5 is written as
# lineStyles.strokeWidth = 5D, line_chart step 17). Choices from the report theme schema.
LINE_STYLES = ("solid", "dashed", "dotted")
# Column and bar chart types (the layouts of add_column_chart() / add_bar_chart()).
COLUMN_AND_BAR_CHART_TYPES = ("clusteredColumnChart", "columnChart", "hundredPercentStackedColumnChart",
                              "clusteredBarChart", "barChart", "hundredPercentStackedBarChart")
# X axis type: Format pane names to the schema's values (categoryAxis.axisType).
AXIS_TYPES = {"Continuous": "Scalar", "Categorical": "Categorical"}
LINE_INTERPOLATIONS = ("linear", "smooth", "step")
LINE_STYLE_CHART_TYPES = ("lineChart", "areaChart", "stackedAreaChart", "hundredPercentStackedAreaChart",
                          "lineStackedColumnComboChart", "lineClusteredColumnComboChart")


class _Chart(_Visual):
    """A subset of the visual class, this class represents charts"""

    # pylint: disable=too-few-public-methods
    # pylint: disable=too-many-locals
    # pylint: disable=too-many-arguments
    # pylint: disable=duplicate-code

    def __init__(self,
                 page,
                 *,
                 visual_id,
                 chart_type,
                 data_source,
                 visual_title,
                 x_axis_title,
                 y_axis_title,
                 x_axis_var,
                 y_axis_var,
                 y_axis_var_aggregation_type,
                 x_position,
                 y_position,
                 height,
                 width,
                 tab_order,
                 z_position,
                 parent_group_id,
                 background_color,
                 background_color_alpha,
                 alt_text="A chart",
                 series_var=None,
                 secondary_y_axis_var=None,
                 secondary_y_axis_var_aggregation_type="Sum"):

        '''This function adds a new chart to a page in a power BI dashboard report.
        Parameters
        ----------

        visual_id: str
            Please choose a unique id to use to identify the chart. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        chart_type: str
            The type of chart to build on the page. Known available types include: ["columnChart","barChart", "clusteredBarChart", ]
        data_source: str
            The name of the dataset you want to use to build the chart. This corresponds to the dataset_name field in the add data functions. You must have already loaded the data to the dashboard.
        visual_title: str
            Give your chart an informative title!:D
        x_axis_title: str
            Text to display on the x axis
        y_axis_title: str
            Text to display on the y axis
        x_axis_var: str
            Column name of a column from data_source that you want to use for the x axis of the chart
        y_axis_var: str
            Column name of a column from data_source that you want to use for the y axis of the chart
        y_axis_var_aggregation_type: str
            Type of aggregation method you want to use to summarize y axis variable. Options: "Sum", "Avg" (or "Average"), "Count" (Power BI's Count: non-blank values; "CountNonNull" is the same), "Min", "Max", "Median", "StandardDeviation", "Variance".
        x_position: int
            The x coordinate of where you want to put the chart on the page. Origin is page's top left corner.
        y_position: int
            The y coordinate of where you want to put the chart on the page. Origin is page's top left corner.
        height: int
            Height of chart on the page
        width: int
            Width of chart on the page
        tab_order: int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        z_position: int
            The z index for the visual. (Larger number means more to the front, smaller number means more to the back). Defaults to 6000
        series_var: str
            Optional column name from data_source for the Legend well: one line (or bar) per value of this column.
        secondary_y_axis_var: str
            Optional column name from data_source for a line chart's secondary y axis (on the right).
            Power BI doesn't allow it together with series_var.
        secondary_y_axis_var_aggregation_type: str
            How to summarize secondary_y_axis_var; the same options as y_axis_var_aggregation_type. Defaults to "Sum".
        '''



        for name, value in (("y_axis_var_aggregation_type", y_axis_var_aggregation_type),
                            ("secondary_y_axis_var_aggregation_type", secondary_y_axis_var_aggregation_type)):
            if value not in AGGREGATION_FUNCTIONS:
                raise ValueError(f"{name} must be one of {sorted(AGGREGATION_FUNCTIONS)}, not {value!r}")
        if secondary_y_axis_var is not None:
            # Recorded in Desktop (line_chart step 19): the Secondary y-axis well refuses
            # fields while the Legend well has one, and only line charts have it.
            if chart_type != "lineChart":
                raise ValueError(f"secondary_y_axis_var needs a lineChart, not {chart_type}")
            if series_var is not None:
                raise ValueError("Power BI doesn't allow a secondary y axis on a line chart with a legend "
                                 "(series_var); use one or the other")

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
        self.visual_json["visual"]["visualType"] = chart_type

        # Fields: the x axis column, and the aggregated y axis column, sorted largest first
        y_field = aggregation(data_source, y_axis_var, y_axis_var_aggregation_type)
        roles = {"Category": [column_projection(data_source, x_axis_var, active=True)]}
        if series_var is not None:
            # The Legend well; recorded from Power BI Desktop (tools/pbipgen/recordings/line_chart)
            roles["Series"] = [column_projection(data_source, series_var)]
        roles["Y"] = [projection(y_field,
                                 f"{_query_name(y_axis_var_aggregation_type)}({data_source}.{y_axis_var})",
                                 f"{_display_name(y_axis_var_aggregation_type)} of {y_axis_var}")]
        if secondary_y_axis_var is not None:
            # The Secondary y-axis well, the same shape as Y (line_chart step 19)
            agg = secondary_y_axis_var_aggregation_type
            roles["Y2"] = [projection(aggregation(data_source, secondary_y_axis_var, agg),
                                      f"{_query_name(agg)}({data_source}.{secondary_y_axis_var})",
                                      f"{_display_name(agg)} of {secondary_y_axis_var}")]
        self.set_query(
            roles,
            sort_definition={"sort": [{"field": y_field, "direction": "Descending"}],
                             "isDefaultSort": True})

        # Axis titles
        self.set_object("categoryAxis", {"titleText": x_axis_title})
        self.set_object("valueAxis", {"titleText": y_axis_title})

        # Write out the new json
        self._save()

    # pylint: disable=too-many-arguments
    def set_legend(self, *,
                   show=None,
                   position=None,
                   show_title=None,
                   title_text=None,
                   font_size=None,
                   font_color=None,
                   bold=None,
                   italic=None,
                   underline=None):
        '''Format the chart's legend (Format visual > Visual > Legend in Power BI Desktop)

        Only the settings you pass are written; the rest keep their current
        values (Power BI's defaults, unless set before). The legend lists the
        values of the chart's Legend field (``series_var``).

        Parameters
        ----------
        show : bool
            Show or hide the legend.
        position : str
            Where the legend goes: "Top" (top left, the default), "TopCenter", "TopRight",
            "Bottom" (bottom left), "BottomCenter", "BottomRight", "Left" (left top),
            "LeftCenter", "Right" (right top) or "RightCenter".
        show_title : bool
            Show the legend's title.
        title_text : str
            The legend's title. Defaults to the Legend field's name.
        font_size : int
            Text size in points, 8 to 60.
        font_color : str
            Text color as a hex code, for example "#252423".
        bold, italic, underline : bool
            Text style.

        Returns
        -------
        The chart, so calls can be chained.
        '''
        if position is not None and position not in LEGEND_POSITIONS:
            raise ValueError(f"position must be one of {', '.join(LEGEND_POSITIONS)}, not {position!r}")
        _check_font_size(font_size)
        check_color("font_color", font_color)
        _check_bools(show=show, show_title=show_title, bold=bold, italic=italic, underline=underline)

        properties = {"show": show, "position": position, "showTitle": show_title,
                      "titleText": title_text, "fontSize": font_size,
                      "labelColor": None if font_color is None else solid_color(font_color),
                      "bold": bold, "italic": italic, "underline": underline}
        return self._update("legend", properties)

    def set_markers(self, *, show=None, shape=None, size=None, color=None, series=None):
        '''Format the data point markers of a line or area chart (Format visual > Visual > Markers)

        Only the settings you pass are written; the rest keep their current values.

        Parameters
        ----------
        show : bool
            Show or hide markers on every data point. Power BI hides them by default.
        shape : str
            "circle", "square", "diamond", "triangle", "x", "shortDash", "longDash" or "plus".
        size : int or float
            Marker size in pixels (greater than 0).
        color : str
            Marker color as a hex code, for example "#118DFF". By default markers match their line.
        series : str
            Format only one line, named as in set_series_color(): its column, or on a chart with a legend
            field, the field's value. By default the settings apply to every line.

        Returns
        -------
        The chart, so calls can be chained.
        '''
        self._check_line_style_chart("Markers")
        _check_bools(show=show)
        if shape is not None and shape not in MARKER_SHAPES:
            raise ValueError(f"shape must be one of {', '.join(MARKER_SHAPES)}, not {shape!r}")
        if size is not None and (isinstance(size, bool) or not isinstance(size, (int, float)) or size <= 0):
            raise ValueError(f"size must be a number greater than 0, not {size!r}")
        check_color("color", color)
        return self._update("lineStyles", {
            "showMarker": show, "markerShape": shape, "markerSize": size,
            "markerColor": None if color is None else solid_color(color)}, series=series)

    # pylint: disable=too-many-arguments
    def set_data_labels(self, *,
                        show=None,
                        position=None,
                        display_units=None,
                        decimal_places=None,
                        minimum_offset=None,
                        font_size=None,
                        color=None,
                        bold=None,
                        italic=None,
                        underline=None):
        '''Format the chart's data labels, the values written next to each data point
        (Format visual > Visual > Data labels)

        Only the settings you pass are written; the rest keep their current values.

        Parameters
        ----------
        show : bool
            Show or hide data labels. Power BI hides them by default on line charts.
        position : str
            "Auto", "Above" or "Under" for line charts; "Auto", "InsideEnd", "OutsideEnd", "InsideCenter"
            or "InsideBase" for column and bar charts.
        display_units : str
            Show values in "Thousands", "Millions", "Billions" or "Trillions", as they are ("None"), or let
            Power BI choose ("Auto", the default).
        decimal_places : int
            How many decimal places to show, 0 or more.
        minimum_offset : int or float
            Minimum distance in pixels between a label and its data point. Setting it turns off Power BI's
            "optimize label display" (the "Auto" offset), as Desktop does.
        font_size : int or float
            Text size in points, 8 to 60.
        color : str
            Text color as a hex code, for example "#252423".
        bold, italic, underline : bool
            Text style.

        Returns
        -------
        The chart, so calls can be chained.
        '''
        # pylint: disable=too-many-locals
        _check_bools(show=show, bold=bold, italic=italic, underline=underline)
        if position is not None and position not in LABEL_POSITIONS:
            raise ValueError(f"position must be one of {', '.join(LABEL_POSITIONS)}, not {position!r}")
        _check_display_units(display_units)
        _check_decimal_places(decimal_places)
        if minimum_offset is not None and (isinstance(minimum_offset, bool)
                                           or not isinstance(minimum_offset, (int, float)) or minimum_offset < 0):
            raise ValueError(f"minimum_offset must be a number, 0 or more, not {minimum_offset!r}")
        _check_font_size(font_size)
        check_color("color", color)
        return self._update("labels", {
            "show": show, "labelPosition": position,
            "labelDisplayUnits": None if display_units is None else DISPLAY_UNITS[display_units],
            "labelPrecision": _whole_number(decimal_places),
            "minimumOffset": minimum_offset,
            "optimizeLabelDisplay": None if minimum_offset is None else False,
            "fontSize": font_size,
            "color": None if color is None else solid_color(color),
            "bold": bold, "italic": italic, "underline": underline})

    def set_lines(self, *, width=None, style=None, interpolation=None, color=None, shade_area=None,
                  series=None):
        '''Format the lines of a line or area chart (Format visual > Visual > Lines)

        Only the settings you pass are written; the rest keep their current values.
        Settings apply to every line in the chart, or with ``series``, to one line.

        Parameters
        ----------
        width : int or float
            Line width in pixels (greater than 0).
        style : str
            "solid" (the default), "dashed" or "dotted".
        interpolation : str
            How points are joined: "linear" (straight lines, the default), "smooth" (curves) or "step".
        color : str
            Line color as a hex code, for example "#118DFF". By default each line takes a theme color.
        shade_area : bool
            Fill the area under the line.
        series : str
            Format only one line, named as in set_series_color(): its column, or on a chart with a legend
            field, the field's value. For one line's color, use set_series_color().

        Returns
        -------
        The chart, so calls can be chained.
        '''
        self._check_line_style_chart("Lines")
        _check_bools(shade_area=shade_area)
        if width is not None and (isinstance(width, bool) or not isinstance(width, (int, float)) or width <= 0):
            raise ValueError(f"width must be a number greater than 0, not {width!r}")
        if style is not None and style not in LINE_STYLES:
            raise ValueError(f"style must be one of {', '.join(LINE_STYLES)}, not {style!r}")
        if interpolation is not None and interpolation not in LINE_INTERPOLATIONS:
            raise ValueError(f"interpolation must be one of {', '.join(LINE_INTERPOLATIONS)}, not {interpolation!r}")
        check_color("color", color)
        if series is not None and color is not None:
            # Desktop keeps one line's color in dataPoint, not lineStyles (step 25).
            raise ValueError("To color one line, use set_series_color(series, color)")
        # Recorded (line_chart step 31): one line's style is a lineStyles entry with the same selector
        # set_series_color() uses, after the entry for the whole chart.
        return self._update("lineStyles", {
            "strokeWidth": width, "lineStyle": style, "lineChartType": interpolation,
            "strokeColor": None if color is None else solid_color(color), "areaShow": shade_area}, series=series)

    # pylint: disable=too-many-arguments, too-many-locals
    def set_y_axis(self, *,
                   start=None,
                   end=None,
                   show=None,
                   show_title=None,
                   title_text=None,
                   display_units=None,
                   decimal_places=None,
                   log_scale=None,
                   invert=None,
                   show_gridlines=None,
                   font_size=None,
                   color=None):
        '''Format the chart's y (value) axis (Format visual > Visual > Y-axis)

        Only the settings you pass are written; the rest keep their current values.

        Parameters
        ----------
        start, end : int or float
            The axis range: its minimum and maximum. By default Power BI fits the range to the data.
        show : bool
            Show or hide the axis.
        show_title : bool
            Show or hide the axis title.
        title_text : str
            The axis title.
        display_units : str
            "Auto", "None", "Thousands", "Millions", "Billions" or "Trillions".
        decimal_places : int
            Decimal places for the axis labels, 0 or more.
        log_scale : bool
            Use a logarithmic scale.
        invert : bool
            Invert the range (largest values at the bottom).
        show_gridlines : bool
            Show or hide the horizontal gridlines.
        font_size : int or float
            Text size of the axis labels, 8 to 60.
        color : str
            Color of the axis labels, as a hex code.

        Returns
        -------
        The chart, so calls can be chained.
        '''
        properties = _axis_properties(start=start, end=end, show=show, show_title=show_title,
                                      title_text=title_text, display_units=display_units,
                                      decimal_places=decimal_places, invert=invert,
                                      show_gridlines=show_gridlines, font_size=font_size, color=color)
        _check_bools(log_scale=log_scale)
        return self._update("valueAxis", {**properties, "logAxisScale": log_scale})

    def set_secondary_y_axis(self, *,
                             start=None,
                             end=None,
                             show=None,
                             show_title=None,
                             title_text=None,
                             display_units=None,
                             decimal_places=None,
                             log_scale=None,
                             font_size=None,
                             color=None):
        '''Format the secondary y axis of a line chart with a secondary_y_axis_var (Format visual > Visual >
        Secondary y-axis)

        Only the settings you pass are written; the rest keep their current values.

        Parameters
        ----------
        start, end : int or float
            The axis range: its minimum and maximum. By default Power BI fits the range to the data.
        show : bool
            Show or hide the axis.
        show_title : bool
            Show or hide the axis title.
        title_text : str
            The axis title.
        display_units : str
            "Auto", "None", "Thousands", "Millions", "Billions" or "Trillions".
        decimal_places : int
            Decimal places for the axis labels, 0 or more.
        log_scale : bool
            Use a logarithmic scale.
        font_size : int or float
            Text size of the axis labels, 8 to 60.
        color : str
            Color of the axis labels, as a hex code.

        Returns
        -------
        The chart, so calls can be chained.
        '''
        if "Y2" not in self.visual_json["visual"]["query"]["queryState"]:
            raise ValueError("This chart has no secondary y axis: add one with secondary_y_axis_var")
        properties = _axis_properties(start=start, end=end, show=show, show_title=show_title,
                                      title_text=title_text, display_units=display_units,
                                      decimal_places=decimal_places, invert=None, show_gridlines=None,
                                      font_size=font_size, color=color)
        _check_bools(log_scale=log_scale)
        properties["logAxisScale"] = log_scale
        # Recorded (line_chart step 35): the secondary axis is its own object, y2Axis, whose properties are the
        # valueAxis names with a "sec" prefix (secStart, secEnd), except show.
        return self._update("y2Axis", {name if name == "show" else "sec" + name[0].upper() + name[1:]: value
                                       for name, value in properties.items()
                                       if name not in ("invertAxis", "gridlineShow")})

    def set_x_axis(self, *,
                   axis_type=None,
                   start=None,
                   end=None,
                   show=None,
                   show_title=None,
                   title_text=None,
                   concatenate_labels=None,
                   display_units=None,
                   decimal_places=None,
                   invert=None,
                   show_gridlines=None,
                   font_size=None,
                   color=None):
        '''Format the chart's x (category) axis (Format visual > Visual > X-axis)

        Only the settings you pass are written; the rest keep their current values.

        Parameters
        ----------
        axis_type : str
            "Continuous" (a number or date scale) or "Categorical" (one label per value). Continuous only works
            when the x axis column is a number or a date.
        start, end : int or float
            The axis range of a continuous axis: its minimum and maximum.
        show : bool
            Show or hide the axis.
        show_title : bool
            Show or hide the axis title.
        title_text : str
            The axis title.
        concatenate_labels : bool
            Join the labels of a hierarchy into one label (for example "2020 Qtr 1").
        display_units : str
            For a continuous number axis: "Auto", "None", "Thousands", "Millions", "Billions" or "Trillions".
        decimal_places : int
            Decimal places for the axis labels of a continuous number axis, 0 or more.
        invert : bool
            Invert the range of a continuous axis.
        show_gridlines : bool
            Show or hide the vertical gridlines.
        font_size : int or float
            Text size of the axis labels, 8 to 60.
        color : str
            Color of the axis labels, as a hex code.

        Returns
        -------
        The chart, so calls can be chained.
        '''
        if axis_type is not None and axis_type not in AXIS_TYPES:
            raise ValueError(f"axis_type must be one of {', '.join(AXIS_TYPES)}, not {axis_type!r}")
        properties = _axis_properties(start=start, end=end, show=show, show_title=show_title,
                                      title_text=title_text, display_units=display_units,
                                      decimal_places=decimal_places, invert=invert,
                                      show_gridlines=show_gridlines, font_size=font_size, color=color)
        _check_bools(concatenate_labels=concatenate_labels)
        return self._update("categoryAxis", {**properties, "concatenateLabels": concatenate_labels,
                                             "axisType": None if axis_type is None else AXIS_TYPES[axis_type]})

    def set_series_color(self, series, color):
        '''Color one line (or one set of columns, bars ...) of the chart (Format visual > Visual > Lines >
        Series > Color)

        Parameters
        ----------
        series : str
            Which line. Without a legend field: the column the line shows, the chart's ``y_axis_var`` or
            ``secondary_y_axis_var``. With a legend field (``series_var``): a value of that field, for example
            "Large" for the line of the stores whose Starting Size is Large.
        color : str
            A hex code, for example "#D64550".

        Returns
        -------
        The chart, so calls can be chained.
        '''
        if color is None:
            raise ValueError("color must be a hex code, for example '#D64550'")
        check_color("color", color)
        selector = self._series_selector(series)
        self.update_object("dataPoint", {"fill": solid_color(color)}, selector=selector)
        self._rewrite()
        return self

    def _series_selector(self, series):
        """The selector Desktop writes for one line: a legend value's data selector (step 29) on a chart with a
        legend field, otherwise the value column's queryRef (step 25)."""
        query_state = self.visual_json["visual"]["query"]["queryState"]
        if "Series" in query_state:
            if not isinstance(series, str):
                raise ValueError(f"series must be a value of the legend field, as text, not {series!r}")
            legend = query_state["Series"]["projections"][0]["field"]["Column"]
            return {"data": [{"scopeId": comparison(EQUAL, column(legend["Expression"]["SourceRef"]["Entity"],
                                                                  legend["Property"]),
                                                   literal_value(series))}]}
        query_refs = {}
        for role in ("Y", "Y2"):
            for item in query_state.get(role, {}).get("projections", []):
                query_refs[item["field"]["Aggregation"]["Expression"]["Column"]["Property"]] = item["queryRef"]
        if series not in query_refs:
            raise ValueError(f"series must be one of the chart's value columns ({', '.join(query_refs)}), "
                             f"not {series!r}")
        return {"metadata": query_refs[series]}

    def set_columns(self, *, space_between_categories=None):
        '''Format the columns (or bars) of a column or bar chart (Format visual > Visual > Columns > Layout)

        Only the settings you pass are written; the rest keep their current values.

        Parameters
        ----------
        space_between_categories : int
            The gap between neighbouring categories' columns, as a percentage (0 to 100) of the space each
            category has. Power BI's default is about 20.

        Returns
        -------
        The chart, so calls can be chained.
        '''
        chart_type = self.visual_json["visual"]["visualType"]
        if chart_type not in COLUMN_AND_BAR_CHART_TYPES:
            raise ValueError(f"set_columns() is for column and bar charts, not {chart_type}")
        if space_between_categories is not None and (
                isinstance(space_between_categories, bool) or not isinstance(space_between_categories, int)
                or not 0 <= space_between_categories <= 100):
            raise ValueError("space_between_categories must be a whole number from 0 to 100, "
                             f"not {space_between_categories!r}")
        # Recorded (column_chart step 07): "Space between categories" 66% is categoryAxis.innerPadding = 66L,
        # a whole-number literal (L), unlike the D numbers recorded so far.
        return self._update("categoryAxis", {
            "innerPadding": _whole_number(space_between_categories)})

    def _check_line_style_chart(self, what):
        chart_type = self.visual_json["visual"]["visualType"]
        if chart_type not in LINE_STYLE_CHART_TYPES:
            raise ValueError(f"{what} can only be set on {', '.join(LINE_STYLE_CHART_TYPES)} charts, not {chart_type}")

    def _update(self, name, properties, *, series=None):
        """Merge the properties that aren't None into a formatting object and rewrite visual.json.

        With ``series``, into the entry for that one line (see _series_selector)."""
        selector = None if series is None else self._series_selector(series)
        properties = {key: value for key, value in properties.items() if value is not None}
        if properties:
            self.update_object(name, properties, selector=selector)
            self._rewrite()
        return self


def _display_name(aggregation_type):
    """The name Desktop shows for an aggregation in a value's label ("Count of Sales").

    Recorded (line_chart step 33): Desktop's Count is CountNonNull, labelled "Count of ...".
    Other names are used as they are.
    """
    return {"CountNonNull": "Count"}.get(aggregation_type, aggregation_type)


def _query_name(aggregation_type):
    """The aggregation's name in a queryRef: Desktop writes Count as "CountNonNull(...)" (step 33)."""
    return {"Count": "CountNonNull"}.get(aggregation_type, aggregation_type)


def _check_bools(**values):
    """Raise ValueError unless each value is None, True or False."""
    for name, value in values.items():
        if value is not None and not isinstance(value, bool):
            raise ValueError(f"{name} must be True or False, not {value!r}")


def _check_font_size(font_size):
    """Raise ValueError unless font_size is None or a number from 8 to 60 (the schema's range)."""
    if font_size is not None and (isinstance(font_size, bool) or not isinstance(font_size, (int, float))
                                  or not 8 <= font_size <= 60):
        raise ValueError(f"font_size must be a number from 8 to 60, not {font_size!r}")


def _axis_properties(*, start, end, show, show_title, title_text, display_units, decimal_places, invert,  # pylint: disable=too-many-arguments
                     show_gridlines, font_size, color):
    """Check the settings set_x_axis() and set_y_axis() share and return them as axis properties."""
    for name, value in (("start", start), ("end", end)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
            raise ValueError(f"{name} must be a number, not {value!r}")
    if start is not None and end is not None and start >= end:
        raise ValueError(f"start ({start}) must be less than end ({end})")
    _check_bools(show=show, show_title=show_title, invert=invert, show_gridlines=show_gridlines)
    _check_display_units(display_units)
    _check_decimal_places(decimal_places)
    _check_font_size(font_size)
    check_color("color", color)
    return {"start": start, "end": end, "show": show, "showAxisTitle": show_title, "titleText": title_text,
            "labelDisplayUnits": None if display_units is None else DISPLAY_UNITS[display_units],
            "labelPrecision": _whole_number(decimal_places), "invertAxis": invert, "gridlineShow": show_gridlines,
            "fontSize": font_size, "labelColor": None if color is None else solid_color(color)}


def _whole_number(value):
    """A whole-number literal (suffix L), for the properties Desktop writes that way: labelPrecision
    (column_chart step 09: Value decimal places 2 is 2L) and innerPadding (step 07). None stays None."""
    return None if value is None else literal(value, suffix="L")


def _check_display_units(display_units):
    if display_units is not None and display_units not in DISPLAY_UNITS:
        raise ValueError(f"display_units must be one of {', '.join(DISPLAY_UNITS)}, not {display_units!r}")


def _check_decimal_places(decimal_places):
    if decimal_places is not None and (isinstance(decimal_places, bool) or not isinstance(decimal_places, int)
                                       or decimal_places < 0):
        raise ValueError(f"decimal_places must be a whole number, 0 or more, not {decimal_places!r}")
