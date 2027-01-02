'''A python class used to model a Power BI dashboard page

'''

# One add_* method per visual type, each with full docstrings, so this module is long.
# pylint: disable=too-many-lines


import os
import warnings

from powerbpy._helpers import renamed_argument

# Power BI's visualType for each layout. Recorded: a Clustered column chart is clusteredColumnChart
# (tools/pbipgen/recordings/column_chart step 03). From the report theme schema: "columnChart" and
# "barChart" are the *stacked* charts, and the 100% stacked ones have their own types.
COLUMN_CHART_TYPES = {"clustered": "clusteredColumnChart", "stacked": "columnChart",
                      "100% stacked": "hundredPercentStackedColumnChart"}
BAR_CHART_TYPES = {"clustered": "clusteredBarChart", "stacked": "barChart",
                   "100% stacked": "hundredPercentStackedBarChart"}

class _Page:
    '''A python class used to model a Power BI dashboard page.

    You should never initiate a page class directly, instead use `Dashboard.new_page()` to create a new page, or `Dashboard.load_page()` to load an existing page. This class is important however because its methods are public. The reason you should never create an instance of the _Page class directly is simple -- it doesn't make sense to have a page not attached to a dashboard.

    Here's an example workflow:
    ```python
    from powerbpy import Dashboard

    # Create a new dashboard
    my_dashboard = Dashboard.create("C:/Users/Russ/PBI_projects/test_dashboard")

    # Create a new page
    page1 = my_dashboard.new_page("Page 1")

    # Add a visual to page 1
    page1.add_text_box(text = "Explanatory text in the bottom right corner",
                 visual_id = "page1_explain_box",
                 height = 200,
                   width= 300,
                     x_position = 1000,
                     y_position = 600,
                     font_size = 15)


    ```

    '''
    # pylint: disable=import-outside-toplevel
    # pylint: disable=too-few-public-methods
    # pylint: disable=too-many-locals

    # Get everything else from the dashboard
    # Attribute delegation (inherit parent instance attributes)
    # pylint: disable=duplicate-code

    def __init__(self,
                 dashboard,
                 page_id=None):

        # Define lists of objects that can be associated with a page
        self.background_images = []
        self.visuals = []



        self.dashboard = dashboard
        self.page_id = page_id

        # create a folder for the new page
        self.page_folder = os.path.join(self.dashboard.pages_folder, self.page_id)
        self.page_json_path = os.path.join(self.page_folder, "page.json")

        # Add subfolders for visuals and stuff
        self.visuals_folder = os.path.join(self.page_folder, "visuals")


    # pylint: disable=too-many-arguments
    def add_background_image(self,
                             img_path,
                             *,
                             alpha = 51,
                             scaling_method = "Fit"):


        '''Add a background image to a page
        Parameters
        ----------
        img_path : str
            The path to the image you want to add. (Can be a relative path because the image is copied to the report folder). Allowed image types are whatever PBI allows you to add manually, so probably, at a minimum, jpeg and png.
        alpha : int
            The transparency of the background image. Must be a whole integer between 1 and 100.
        scaling_method : str
            The method used to scale the image available options include ["Fit", ]

        Notes
        ----
        Here's some example code that adds a background image to a page:

        ```python
        page1.add_background_image(img_path = "examples/data/Taipei_skyline_at_sunset_20150607.jpg",
            alpha = 51,
            scaling_method = "Fit")
        ```
        And here's what the dashboard looks like, now that we've added a background image:
        ![Background Image Example](https://github.com/Russell-Shean/powerbpy/raw/main/docs/assets/images/background_image_example.png?raw=true "Background Image Example")
        '''

        # Local import avoids circular import at module load
        from powerbpy.background_image import _BackgroundImage

        background_image = _BackgroundImage(self,
                         img_path,
                         alpha,
                         scaling_method)

        self.background_images.append(background_image)
        return background_image

    # pylint: disable=too-many-arguments
    def add_chart(self,
                  *,
                  visual_id,
                 data_source,
                 x_axis_title,
                 y_axis_title,
                 x_axis_var,
                 y_axis_var,
                 y_axis_var_aggregation_type,
                 x_position,
                 y_position,
                 height,
                 width,
                 chart_type="columnChart",
                 background_color="#FFFFFF",
                 background_color_alpha=None,
                 tab_order = -1001,
                 z_position = 6000,
                 parent_group_id = None,
                 alt_text="A chart",
                 visual_title=None,
                 chart_title=None,
                 series_var=None):

        '''Add a bar chart to a page
        Parameters
        ----------

        visual_id : str
            Please choose a unique id to use to identify the chart. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        chart_type : str
            The type of chart to build on the page. Known available types include: ["columnChart", "barChart", "clusteredBarChart" ]
        data_source : str
            The name of the dataset you want to use to build the chart. This corresponds to the dataset_name field in the add data functions. You must have already loaded the data to the dashboard.
        visual_title : str
            The title that displays above the chart.
        chart_title : str
            Deprecated: the old name of visual_title. It still works, with a DeprecationWarning.
        x_axis_title : str
            Text to display on the x axis
        y_axis_title : str
            Text to display on the y axis
        x_axis_var : str
            Column name of a column from data_source that you want to use for the x axis of the chart
        y_axis_var : str
            Column name of a column from data_source that you want to use for the y axis of the chart
        y_axis_var_aggregation_type : str
            Type of aggregation method you want to use to summarize y axis variable. Options: "Sum", "Avg" (or "Average"), "Count" (Power BI's Count: non-blank values; "CountNonNull" is the same), "Min", "Max", "Median", "StandardDeviation", "Variance".
        x_position : int
            The x coordinate of where you want to put the chart on the page. The origin is the page's top left corner.
        y_position : int
            The y coordinate of where you want to put the chart on the page. The origin is the page's top left corner.
        height : int
            The height of the chart on the page
        width : int
            The width of the chart on the page
        tab_order : int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        alt_text : str
            Alternate text for the visualization can be provided as an argument. This is important for screen readers (accessibility) or if the visualization doesn't load properly.
        parent_group_id : str
            This should be a valid id code for another Power BI visual. If supplied the current visual will be nested inside the parent group.
        z_position : int
            The z index for the visual. (Larger numbers mean more to the front, smaller numbers mean more to the back). Defaults to 6000.
        series_var : str
            Optional column name from data_source to put in the chart's Legend well: one line or bar per value of this column.
        '''

        from powerbpy.chart import _Chart

        visual_title = renamed_argument("chart_title", chart_title, "visual_title", visual_title)

        chart = _Chart(self,
                      visual_id=visual_id,
                      chart_type=chart_type,
                 data_source=data_source,
                 visual_title=visual_title,
                 x_axis_title=x_axis_title,
                 y_axis_title=y_axis_title,
                 x_axis_var=x_axis_var,
                 y_axis_var=y_axis_var,
                 y_axis_var_aggregation_type=y_axis_var_aggregation_type,
                 x_position=x_position,
                 y_position=y_position,
                 height=height,
                 width=width,
                 tab_order=tab_order,
                 z_position=z_position,
                 parent_group_id=parent_group_id,
                 alt_text=alt_text,
                 background_color=background_color,
                 background_color_alpha=background_color_alpha,
                 series_var=series_var)

        self.visuals.append(chart)
        return chart

    # pylint: disable=too-many-arguments
    def add_line_chart(self,
                       *,
                       visual_id,
                       data_source,
                       x_axis_var,
                       y_axis_var,
                       x_position,
                       y_position,
                       height,
                       width,
                       y_axis_var_aggregation_type="Sum",
                       series_var=None,
                       secondary_y_axis_var=None,
                       secondary_y_axis_var_aggregation_type="Sum",
                       show_legend=None,
                       legend_position=None,
                       show_markers=None,
                       show_data_labels=None,
                       line_width=None,
                       y_axis_start=None,
                       y_axis_end=None,
                       secondary_y_axis_start=None,
                       secondary_y_axis_end=None,
                       visual_title=None,
                       x_axis_title=None,
                       y_axis_title=None,
                       background_color="#FFFFFF",
                       background_color_alpha=None,
                       tab_order=-1001,
                       z_position=6000,
                       parent_group_id=None,
                       alt_text="A line chart"):

        '''Add a line chart to a page

        The JSON matches what Power BI Desktop writes for a line chart (recorded
        with tools/pbipgen, recordings/line_chart): the x axis column in the
        Category well, the aggregated y axis column in the Y well, optionally a
        column in the Legend well, sorted by the y value, largest first.

        Parameters
        ----------
        visual_id : str
            A unique id for the chart.
        data_source : str
            The name of the dataset to use. You must have already loaded the data to the dashboard.
        x_axis_var : str
            Column name from data_source for the x axis.
        y_axis_var : str
            Column name from data_source for the y axis.
        x_position : int
            The x coordinate of the chart on the page. The origin is the page's top left corner.
        y_position : int
            The y coordinate of the chart on the page. The origin is the page's top left corner.
        height : int
            The height of the chart on the page.
        width : int
            The width of the chart on the page.
        y_axis_var_aggregation_type : str
            How to summarize the y axis column. Defaults to "Sum". Options: "Sum", "Avg" (or "Average"), "Count" (Power BI's Count: non-blank values; "CountNonNull" is the same), "Min", "Max", "Median", "StandardDeviation", "Variance".
        series_var : str
            Optional column name from data_source for the Legend well: one line per value of this column.
        secondary_y_axis_var : str
            Optional column name from data_source for a second line, measured on a secondary y axis on the right.
            Power BI doesn't allow it together with series_var.
        secondary_y_axis_var_aggregation_type : str
            How to summarize secondary_y_axis_var. Defaults to "Sum"; the same options as y_axis_var_aggregation_type.
        show_legend : bool
            Show or hide the legend. By default Power BI shows it when there is a series_var.
        legend_position : str
            Where the legend goes: "Top" (top left, the default), "TopCenter", "TopRight", "Bottom", "BottomCenter",
            "BottomRight", "Left", "LeftCenter", "Right" or "RightCenter". For more legend settings, call
            set_legend() on the returned chart.
        show_markers : bool
            Show a marker on every data point. Power BI hides them by default. For the marker's shape, size and
            color, call set_markers() on the returned chart.
        show_data_labels : bool
            Write each data point's value next to it. Power BI hides them by default. For their position and text,
            call set_data_labels() on the returned chart.
        line_width : int or float
            Width of the lines in pixels. For dashed, smooth or step lines and line colors, call set_lines() on the
            returned chart.
        y_axis_start, y_axis_end : int or float
            A fixed y axis range (minimum and maximum). By default Power BI fits the range to the data. For more
            axis settings, call set_y_axis() on the returned chart.
        secondary_y_axis_start, secondary_y_axis_end : int or float
            A fixed range for the secondary y axis (needs secondary_y_axis_var). For more settings, call
            set_secondary_y_axis() on the returned chart.
        visual_title : str
            The title above the chart.
        x_axis_title : str
            Text for the x axis. Defaults to x_axis_var.
        y_axis_title : str
            Text for the y axis. Defaults to y_axis_var.
        background_color : str
            The chart's background color. Defaults to white.
        background_color_alpha : int
            Transparency of the background color, from 0 to 100.
        tab_order : int
            Where the visual comes in the page's keyboard (Tab) navigation order; lower numbers come first. See add_chart() for details. Defaults to -1001.
        z_position : int
            The z index for the visual. Larger numbers are further to the front. Defaults to 6000.
        parent_group_id : str
            The id of a group visual to put the chart in.
        alt_text : str
            Alternate text for screen readers. Defaults to "A line chart".

        Returns
        -------
        The new chart (a _Chart).
        '''

        from powerbpy.chart import _Chart

        chart = _Chart(self,
                              visual_id=visual_id,
                              chart_type="lineChart",
                              data_source=data_source,
                              x_axis_var=x_axis_var,
                              y_axis_var=y_axis_var,
                              y_axis_var_aggregation_type=y_axis_var_aggregation_type,
                              series_var=series_var,
                              secondary_y_axis_var=secondary_y_axis_var,
                              secondary_y_axis_var_aggregation_type=secondary_y_axis_var_aggregation_type,
                              visual_title=visual_title,
                              x_axis_title=x_axis_var if x_axis_title is None else x_axis_title,
                              y_axis_title=y_axis_var if y_axis_title is None else y_axis_title,
                              x_position=x_position,
                              y_position=y_position,
                              height=height,
                              width=width,
                              background_color=background_color,
                              background_color_alpha=background_color_alpha,
                              tab_order=tab_order,
                              z_position=z_position,
                              parent_group_id=parent_group_id,
                              alt_text=alt_text)
        self.visuals.append(chart)
        chart.set_legend(show=show_legend, position=legend_position) \
             .set_markers(show=show_markers) \
             .set_data_labels(show=show_data_labels) \
             .set_lines(width=line_width) \
             .set_y_axis(start=y_axis_start, end=y_axis_end)
        if secondary_y_axis_start is not None or secondary_y_axis_end is not None:
            chart.set_secondary_y_axis(start=secondary_y_axis_start, end=secondary_y_axis_end)
        return chart

    # pylint: disable=too-many-arguments, too-many-locals
    def add_column_chart(self,
                         *,
                         visual_id,
                         data_source,
                         x_axis_var,
                         y_axis_var,
                         x_position,
                         y_position,
                         height,
                         width,
                         layout="clustered",
                         y_axis_var_aggregation_type="Sum",
                         series_var=None,
                         show_legend=None,
                         legend_position=None,
                         show_data_labels=None,
                         y_axis_start=None,
                         y_axis_end=None,
                         visual_title=None,
                         x_axis_title=None,
                         y_axis_title=None,
                         background_color="#FFFFFF",
                         background_color_alpha=None,
                         tab_order=-1001,
                         z_position=6000,
                         parent_group_id=None,
                         alt_text="A column chart"):
        '''Add a column chart (vertical bars) to the page

        The x axis shows the categories and the y axis the summarized values. Format it further with the returned
        chart's set_legend(), set_data_labels(), set_x_axis(), set_y_axis() and set_series_color().

        Parameters
        ----------
        visual_id : str
            A unique id for the chart on this page.
        data_source : str
            The dataset (table) the columns come from.
        x_axis_var : str
            The column whose values are the categories (one column, or group of columns, each).
        y_axis_var : str
            The column whose values are summarized into column heights.
        x_position, y_position, height, width : int or float
            Where the chart goes and its size, in pixels.
        layout : str
            "clustered" (the default; columns of a legend's groups side by side), "stacked" (on top of each
            other) or "100% stacked" (stacked, each category filling the height).
        y_axis_var_aggregation_type : str
            How to summarize the y axis column. Defaults to "Sum". Options: "Sum", "Avg" (or "Average"), "Count"
            (Power BI's Count: non-blank values), "Min", "Max", "Median", "StandardDeviation", "Variance".
        series_var : str
            A column whose values split each category into groups of columns (the Legend well).
        show_legend, legend_position
            See set_legend().
        show_data_labels : bool
            Show each column's value.
        y_axis_start, y_axis_end : int or float
            A fixed y axis range. By default Power BI fits the range to the data.
        visual_title : str
            The title above the chart.
        x_axis_title, y_axis_title : str
            Axis titles. Default to the column names.
        background_color : str
            Background color as a hex code. Defaults to white.
        background_color_alpha : int
            Background transparency, 0 (opaque) to 100.
        tab_order, z_position, parent_group_id, alt_text
            As for the other visuals.

        Returns
        -------
        The new chart (a _Chart).
        '''
        return self._add_bar_family(COLUMN_CHART_TYPES,
                                    visual_id=visual_id,
                                    data_source=data_source,
                                    x_axis_var=x_axis_var,
                                    y_axis_var=y_axis_var,
                                    x_position=x_position,
                                    y_position=y_position,
                                    height=height,
                                    width=width,
                                    layout=layout,
                                    y_axis_var_aggregation_type=y_axis_var_aggregation_type,
                                    series_var=series_var,
                                    show_legend=show_legend,
                                    legend_position=legend_position,
                                    show_data_labels=show_data_labels,
                                    y_axis_start=y_axis_start,
                                    y_axis_end=y_axis_end,
                                    visual_title=visual_title,
                                    x_axis_title=x_axis_title,
                                    y_axis_title=y_axis_title,
                                    background_color=background_color,
                                    background_color_alpha=background_color_alpha,
                                    tab_order=tab_order,
                                    z_position=z_position,
                                    parent_group_id=parent_group_id,
                                    alt_text=alt_text)

    # pylint: disable=too-many-arguments, too-many-locals
    def add_bar_chart(self,
                      *,
                      visual_id,
                      data_source,
                      x_axis_var,
                      y_axis_var,
                      x_position,
                      y_position,
                      height,
                      width,
                      layout="clustered",
                      y_axis_var_aggregation_type="Sum",
                      series_var=None,
                      show_legend=None,
                      legend_position=None,
                      show_data_labels=None,
                      y_axis_start=None,
                      y_axis_end=None,
                      visual_title=None,
                      x_axis_title=None,
                      y_axis_title=None,
                      background_color="#FFFFFF",
                      background_color_alpha=None,
                      tab_order=-1001,
                      z_position=6000,
                      parent_group_id=None,
                      alt_text="A bar chart"):
        '''Add a bar chart (horizontal bars) to the page

        The same as add_column_chart(), turned on its side. The argument names keep Power BI's meaning: the
        "x axis" is the category axis, drawn down the left side, and the "y axis" is the value axis, drawn along
        the bottom. So x_axis_var is the column of categories, y_axis_var the column summarized into bar
        lengths, and y_axis_start / y_axis_end set the range of the value axis.

        Parameters
        ----------
        See add_column_chart(). alt_text defaults to "A bar chart".

        Returns
        -------
        The new chart (a _Chart).
        '''
        return self._add_bar_family(BAR_CHART_TYPES,
                                    visual_id=visual_id,
                                    data_source=data_source,
                                    x_axis_var=x_axis_var,
                                    y_axis_var=y_axis_var,
                                    x_position=x_position,
                                    y_position=y_position,
                                    height=height,
                                    width=width,
                                    layout=layout,
                                    y_axis_var_aggregation_type=y_axis_var_aggregation_type,
                                    series_var=series_var,
                                    show_legend=show_legend,
                                    legend_position=legend_position,
                                    show_data_labels=show_data_labels,
                                    y_axis_start=y_axis_start,
                                    y_axis_end=y_axis_end,
                                    visual_title=visual_title,
                                    x_axis_title=x_axis_title,
                                    y_axis_title=y_axis_title,
                                    background_color=background_color,
                                    background_color_alpha=background_color_alpha,
                                    tab_order=tab_order,
                                    z_position=z_position,
                                    parent_group_id=parent_group_id,
                                    alt_text=alt_text)

    def _add_bar_family(self, chart_types, *, layout, show_legend, legend_position, show_data_labels, y_axis_start,
                        y_axis_end, x_axis_title, y_axis_title, **arguments):
        """Shared by add_column_chart() and add_bar_chart(): chart_types maps each layout to its visualType."""
        from powerbpy.chart import _Chart

        if layout not in chart_types:
            raise ValueError(f"layout must be one of {', '.join(chart_types)}, not {layout!r}")
        chart = _Chart(self,
                       chart_type=chart_types[layout],
                       x_axis_title=arguments["x_axis_var"] if x_axis_title is None else x_axis_title,
                       y_axis_title=arguments["y_axis_var"] if y_axis_title is None else y_axis_title,
                       **arguments)
        self.visuals.append(chart)
        chart.set_legend(show=show_legend, position=legend_position) \
             .set_data_labels(show=show_data_labels) \
             .set_y_axis(start=y_axis_start, end=y_axis_end)
        return chart

    # pylint: disable=too-many-arguments
    def add_text_box(self,
                     *,
                 text,
                 visual_id,
                 height,
                 width,
                 x_position,
                 y_position,
                 z_position=6000,
                 tab_order=-1001,
                 parent_group_id=None,
                 alt_text="A text box",
                 text_align="left",
                 font_weight = "bold",
                 font_size=32,
                 font_color="#000000",
                 background_color = None,
                 background_color_alpha=None,
                 fill_color=None,
                 fill_color_alpha=None):

        '''Add a text box to a page

        Parameters
        ----------
        text : str
            The text you want to display in the box.
        visual_id : str
            Please choose a unique id to use to identify the text box. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        height :int
            The height of the text box on the page.
        width : int
            The width of the text box on the page.
        x_position : int
            The x coordinate of where you want to put the text box on the page. The origin is the page's top left corner.
        y_position : int
            The y coordinate of where you want to put the text box on the page. The origin is the page's top left corner.
        z_position : int
            The z index for the visual. (Larger numbers mean more to the front, smaller numbers mean more to the back). Defaults to 6000.
        tab_order : int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        text_align : str
            Horizontal alignment of the text: "left", "center" or "right". Defaults to "left".
        font_weight : str
            This is an option to change the font's weight. Defaults to bold.
        font_size : int
            The font size in pts. Must be a whole integer. Defaults to 32 pt.
        font_color : str
            Hex code for the font color you'd like to use. Defaults to black (#000000).
        background_color : str
            Hex code for the background color of the text box. Defaults to None (transparent).
        parent_group_id : str
            This should be a valid id code for another Power BI visual. If supplied the current visual will be nested inside the parent group.
        alt_text : str
            Alternate text for the visualization can be provided as an argument. This is important for screen readers (accessibility) or if the visualization doesn't load properly.

        Notes
        -----
        This function creates a new text box on a page.
        '''

        from powerbpy.text_box import _TextBox

        text_box = _TextBox(self,
                 text=text,
                 visual_id=visual_id,
                 height=height,
                 width=width,
                 x_position=x_position,
                 y_position=y_position,
                 z_position=z_position,
                 tab_order=tab_order,
                 parent_group_id=parent_group_id,
                 alt_text=alt_text,
                 text_align=text_align,
                 font_weight=font_weight,
                 font_size=font_size,
                 font_color=font_color,
                 background_color=background_color,
                 background_color_alpha=background_color_alpha,
                 fill_color=fill_color,
                 fill_color_alpha=fill_color_alpha)

        self.visuals.append(text_box)
        return text_box

    # pylint: disable=too-many-arguments
    def add_button(self,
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
                 alt_text="A button",
                 parent_group_id=None):

        '''Add a button to a page

        Parameters
        ----------
        label : str
            The text you want to display inside the button
        visual_id : str
            Please choose a unique id to use to identify the button. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        height : int
            The height of the text box on the page
        width : int
            The width of the text box on the page
        x_position : int
            The x coordinate of where you want to put the text box on the page. The origin is the page's top left corner.
        y_position : int
            The y coordinate of where you want to put the text box on the page. The origin is the page's top left corner.
        z_position : int
            The z index for the visual. (Larger numbers mean more to the front, smaller numbers mean more to the back). Defaults to 6000.
        tab_order : int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        fill_color : str
            Hex code for the background (fill) color you'd like to use for the button. Defaults to blue (#3086C3).
        fill_color_alpha : int
            The transparency of the fill color. Must be a whole integer between 1 and 100. Defaults to 0, (100% not transparent).
        url_link : str
            Optional argument. If provided, the button will navigate to this URL. Should be a full, not relative url.
        page_navigation_link : str
            Optional argument. If provided the button will navigate to this page in the report. Must be a valid page_id already present in the report.
        parent_group_id : str
            This should be a valid id code for another Power BI visual. If supplied the current visual will be nested inside the parent group.
        alt_text : str
            Alternate text for the visualization can be provided as an argument. This is important for screen readers (accessibility) or if the visualization doesn't load properly.

        Notes
        -----
        This function creates a new button on a page.
        '''

        from powerbpy.button import _Button

        button = _Button(self,
                 label=label,
                 visual_id=visual_id,
                 height=height,
                 width=width,
                 x_position=x_position,
                 y_position=y_position,
                 z_position =z_position,
                 tab_order=tab_order,
                 background_color=background_color,
                 background_color_alpha=background_color_alpha,
                 url_link = url_link,
                 page_navigation_link = page_navigation_link,
                 alt_text=alt_text,
                 parent_group_id=parent_group_id)

        self.visuals.append(button)
        return button

    # pylint: disable=too-many-arguments
    def add_slicer(self,
                   *,
                  data_source,
               column_name,
               visual_id,
               height,
               width,
               x_position,
               y_position,
               z_position = 6000,
               tab_order=-1001,
               title = None,
               background_color = None,
               parent_group_id = None,
               alt_text= "A slicer",
               background_color_alpha=None,
               default_value=None):

        '''Add a slicer to a page

        Parameters
        ----------
        data_source : str
            This is the name of the dataset that you want to use to populate the slicer with.
        column_name : str
            This is the name of the measure (or variable) name you want to use to populate the slicer with.
        visual_id : str
            Please choose a unique id to use to identify the slicer. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        height : int
            The height of the slicer on the page.
        width : int
            The width of the slicer on the page.
        x_position : int
            The x coordinate of where you want to put the slicer on the page. The origin is the page's top left corner.
        y_position : int
            The y coordinate of where you want to put the slicer on the page. The origin is the page's top left corner.
        z_position : int
            The z index for the visual. (Larger numbers mean more to the front, smaller numbers mean more to the back). Defaults to 6000.
        tab_order : int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        title : str
            An optional title to add to the slicer.
        background_color : str
            Hex code for the background color of the slicer. Defaults to None (transparent).
        parent_group_id : str
            This should be a valid id code for another Power BI visual. If supplied the current visual will be nested inside the parent group.
        alt_text : str
            Alternate text for the visualization can be provided as an argument. This is important for screen readers (accessibility) or if the visualization doesn't load properly.
        default_value : str
            Optional. A value from column_name that the slicer starts with selected. Defaults to None: nothing is selected, so the report opens showing all data.

        Notes
        ------
        This function creates a new slicer on a page.
        '''

        from powerbpy.slicer import _Slicer

        slicer = _Slicer(self,
                data_source=data_source,
               column_name=column_name,
               visual_id=visual_id,
               height=height,
               width=width,
               x_position=x_position,
               y_position=y_position,
               z_position=z_position,
               tab_order=tab_order,
               visual_title=title,
               parent_group_id=parent_group_id,
               alt_text = alt_text,
                 background_color=background_color,
                 background_color_alpha=background_color_alpha,
                 default_value=default_value)

        self.visuals.append(slicer)
        return slicer

    # pylint: disable=too-many-arguments
    def add_card(self,
                  *,
                 data_source,
             measure_name,
             visual_id,
             height,
             width,
             x_position,
             y_position,
             z_position = 6000,
             tab_order=-1001,
             card_title = None,
             font_weight = "bold",
             font_size=32,
             font_color="#000000",
             background_color = None,
             background_color_alpha = None,
             parent_group_id = None,
             alt_text="A card"):

        '''Add a card to a page

        Parameters
        ----------
        data_source : str
            This is the name of the dataset that you want to use to populate the card with.
        measure_name : str
            This is the name of the measure (or variable) name you want to use to populate the card with.
        visual_id : str
            Please choose a unique id to use to identify the card. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        height : int
            The height of the card on the page.
        width : int
            The width of the card on the page.
        x_position : int
            The x coordinate of where you want to put the card on the page. The origin is the page's top left corner.
        y_position : int
            The y coordinate of where you want to put the card on the page. The origin is the page's top left corner.
        z_position : int
            The z index for the visual. (Larger numbers mean more to the front, smaller numbers mean more to the back). Defaults to 6000.
        tab_order : int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        card_title : int
            An optional title to add to the card.
        font_weight : str
            This is an option to change the font's weight. Defaults to bold.
        font_size : int
            The font size in pts. Must be a whole integer. Defaults to 32 pt.
        font_color : str
            Hex code for the font color you'd like to use. Defaults to black (#000000).
        background_color : str
            Hex code for the background color of the card. Defaults to None (transparent).
        parent_group_id : str
            This should be a valid id code for another Power BI visual. If supplied the current visual will be nested inside the parent group.
        alt_text : str
            Alternate text for the visualization can be provided as an argument. This is important for screen readers (accessibility) or if the visualization doesn't load properly.

        Notes
        -----
        This function creates a new card on a page.
        '''



        from powerbpy.card import _Card

        card = _Card(self,
                 data_source=data_source,
             measure_name=measure_name,
             visual_id=visual_id,
             height=height,
             width=width,
             x_position=x_position,
             y_position=y_position,
             z_position = z_position,
             tab_order=tab_order,
             visual_title = card_title,
             font_weight = font_weight,
             font_size=font_size,
             font_color=font_color,
             background_color = background_color,
             background_color_alpha=background_color_alpha,
             parent_group_id = parent_group_id,
             alt_text=alt_text)

        self.visuals.append(card)
        return card

    # pylint: disable=too-many-arguments
    def add_shape_map(self,
                      *,
                   visual_id,
                  data_source,
                  shape_file_path,
                  map_title,
                  location_var,
                  color_var,
                  color_palette,
                  height,
                  width,
                  x_position,
                  y_position,
                  add_legend = True,
                  static_bin_breaks = None,
                  percentile_bin_breaks = None,
                  filtering_var = None,
                  z_position = 6000,
                  tab_order=-1001,
                  parent_group_id = None,
                 alt_text = "A shape map",
                 background_color = None,
                 background_color_alpha=None):

        '''Add a map to a page
        ![Example of a shape map created by the function](https://github.com/Russell-Shean/powerbpy/raw/main/docs/assets/images/page2.gif?raw=true "Example Shape Map")

        Parameters
        ----------
        visual_id : str
            Please choose a unique id to use to identify the map. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        data_source : str
            The name of the dataset you want to use to build the map. This corresponds to the dataset_name field in the add data functions. You must have already loaded the data to the dashboard.
        shape_file_path : str
            A path to a shapefile that you want to use to build the map. This file can be any valid shapefile accepted by Power BI. In this example dashboard I use a geojson, but presumably an ArcGIS file with a .shp extension would also work. This shape file will be added to the dashboard's registered resources.
        map_title : str
            The title you want to put above the map.
        location_var : str
            The name of the column in data_source that you want to use for the location variable on the map. This should also correspond to the geography of your shape file.
        color_var : str
            The name of the column in data_source that you want to use for the color variable on the map. This variable should be numeric.
        filtering_var : str
            Optional. The name of a column in data source that you want to use to filter the color variable on the map. This must be supplied if providing percentile_bin_breaks. If you want to use percentiles without filtering (ie on static data), you should calculate the percentiles yourself and pass them to static_bin_breaks. Do not provide both static_bin_breaks and a filtering_var.
        static_bin_breaks : list
            This should be a list of numbers that you want to use to create bins in your data. There should be one more entry in the list than the number of bins you want and therefore the number of colors passed to the color_palette argument. The function will create bins between the first and second number, second and third, third and fourth, etc. A filtering_var cannot be provided if static_bin_breaks is provided. Use percentile bin breaks instead.
        color_palette : list
            A list of hex codes to use to color your data. There should be one fewer than the number of bins.
        add_legend : bool
            True or False, would you like to add the default legend? (By default legend, I mean this function's default, not the Power BI default).
        percentile_bin_breaks : list
            This should be a list of percentiles between 0 and 1 that you want to us to create bins in your data. If provided, a filtering_var must also be provided. This will create Power BI measures that dynamically update when the data is filtered by things such as slicers. There should be one more entry in the list than the number of bins you want and therefore the number of colors passed to the color_palette argument. Here's an example use case: to create 5 equal sized bins pass this list: [0,0.2,0.4,0.6,0.8,1]
        height : int
            The height of the map on the page.
        width : int
            The width of the map on the page.
        x_position : int
            The x coordinate of where you want to put the map on the page. The origin is the page's top left corner.
        y_position : int
            The y coordinate of where you want to put the map on the page. The origin is the page's top left corner.
        z_position : int
            The z index for the visual. (Larger numbers mean more to the front, smaller numbers mean more to the back). Defaults to 6000.
        tab_order : int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        parent_group_id : str
            This should be a valid id code for another Power BI visual. If supplied the current visual will be nested inside the parent group.
        alt_text : str
            Alternate text for the visualization can be provided as an argument. This is important for screen readers (accessibility) or if the visualization doesn't load properly.

        Notes
        -----
        This function creates a new choropleth map on a page.
        '''

        from powerbpy.shape_map import _ShapeMap

        shape_map = _ShapeMap(self,
                   visual_id=visual_id,
                  data_source=data_source,
                  shape_file_path=shape_file_path,
                  map_title=map_title,
                  location_var=location_var,
                  color_var=color_var,
                  color_palette=color_palette,
                  height=height,
                  width=width,
                  x_position=x_position,
                  y_position=y_position,
                  add_legend = add_legend,
                  static_bin_breaks = static_bin_breaks,
                  percentile_bin_breaks = percentile_bin_breaks,
                  filtering_var = filtering_var,
                  z_position = z_position,
                  tab_order=tab_order,
                  parent_group_id = parent_group_id,
                 alt_text = alt_text,
                 background_color=background_color,
                 background_color_alpha=background_color_alpha)

        self.visuals.append(shape_map)
        return shape_map

    # pylint: disable=too-many-arguments
    def add_sankey_chart(self,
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
                            visual_title=None,
                            link_colors=None,
                            alt_text="A Sankey chart",
                            parent_group_id=None,
                            background_color="#FFFFFF",
                            background_color_alpha=None,
                            visual_title_font_size = 17,
                            tab_order = -1001,
                            z_position = 6000,
                            chart_title=None,
                            chart_title_font_size=None):


        '''Add a Sankey chart to a page
        Parameters
        ----------
        visual_id : str
            Please choose a unique id to use to identify the chart. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        data_source : str
            The name of the dataset you want to use to build the chart. This corresponds to the dataset_name field in the add data functions. You must have already loaded the data to the dashboard.
        starting_var : str
            Which variable from the data_source, do you want to use for the left side of the Sankey chart?
        starting_var_values : list
            The values of starting_var that you want to give link colours to, usually all of its unique values. They choose link colours only: the chart draws a node for every value in the data, whether it is listed or not, and Power BI's Sankey visual decides the order of the nodes itself.
        ending_var : str
            Which variable from the data_source, do you want to use for the right side of the Sankey chart?
        ending_var_values : list
            The values of ending_var that you want to give link colours to, usually all of its unique values. Like starting_var_values, they don't change which nodes are drawn or their order.
        values_from_var : str
            This is the variable that you want to count unique instances of as grouped by starting and ending variables. For now it only counts unique variables, but I'd like to add the option to provide a sum too.
        visual_title : str
            Title to display above the chart.
        alt_text : str
            Alternate text for the visualization can be provided as an argument. This is important for screen readers (accessibility) or if the visualization doesn't load properly.
        visual_title_font_size : int
            Font size of the title. Defaults to 17.
        chart_title, chart_title_font_size :
            Deprecated: the old names of visual_title and visual_title_font_size. They still work, with a DeprecationWarning.
        link_colors : list
            Hex colour codes for the links, one per pair of values: len(starting_var_values) * len(ending_var_values) colours, in the order (first starting value, first ending value), (first starting value, second ending value), and so on. If not provided, every link leaving the same starting value gets the same theme colour.
        x_position : int
            The x coordinate of where you want to put the chart on the page. The origin is the page's top left corner.
        y_position : int
            The y coordinate of where you want to put the chart on the page. The origin is the page's top left corner.
        height : int
            The height of the chart on the page
        width : int
            The width of the chart on the page
        tab_order : int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        z_position : int
            The z index for the visual. (Larger numbers mean more to the front, smaller numbers mean more to the back). Defaults to 6000.
        parent_group_id : str
            This should be a valid id code for another Power BI visual. If supplied the current visual will be nested inside the parent group.
        '''



        from powerbpy.sankey_chart import _SankeyChart

        visual_title = renamed_argument("chart_title", chart_title, "visual_title", visual_title)
        visual_title_font_size = renamed_argument("chart_title_font_size", chart_title_font_size,
                                                  "visual_title_font_size", visual_title_font_size,
                                                  new_default=17)

        sankey_chart = _SankeyChart(self,
                            visual_id=visual_id,
                            data_source=data_source,
                            starting_var=starting_var,
                            starting_var_values=starting_var_values,
                            ending_var=ending_var,
                            ending_var_values=ending_var_values,
                            values_from_var=values_from_var,
                            x_position=x_position,
                            y_position=y_position,
                            height=height,
                            width=width,
                            visual_title=visual_title,
                            link_colors=link_colors,
                            alt_text=alt_text,
                            parent_group_id=parent_group_id,
                            background_color=background_color,
                            background_color_alpha=background_color_alpha,
                            visual_title_font_size = visual_title_font_size,
                            tab_order = tab_order,
                            z_position = z_position)

        self.visuals.append(sankey_chart)
        return sankey_chart

    def add_sanky_chart(self, **kwargs):
        '''Deprecated: the old, misspelled name of add_sankey_chart(). It still works, with a DeprecationWarning.'''
        warnings.warn("add_sanky_chart() is deprecated; use add_sankey_chart()", DeprecationWarning, stacklevel=2)
        return self.add_sankey_chart(**kwargs)

    # pylint: disable=too-many-arguments
    def add_table(self,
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
                            background_color_alpha=None ):

        '''Add a table to a page
        Parameters
        ----------

        visual_id : str
            Please choose a unique id to use to identify the table. PBI defaults to using a UUID, but it'd probably be easier if you choose your own id.
        data_source : str
            The name of the dataset you want to use to display in the table. This corresponds to the dataset_name field in the add data functions. You must have already loaded the data to the dashboard.
        variables : list
            The variables from the dataset that you want to include in the table.
        table_title : str
            Optional. Title to display above the table.
        table_title_font_size : int
            Optional. The font size of the table's title. Should be a valid font size number.
        column_widths : dict
            Optional. Provide the width of columns. Provide the widths as a dictionary with column names as keys and widths as values.
        x_position : int
            The x coordinate of where you want to put the table on the page. The origin is the page's top left corner.
        y_position : int
            The y coordinate of where you want to put the table on the page. The origin is the page's top left corner.
        height : int
            The height of the table on the page.
        width : int
            The width of the table on the page.
        tab_order : int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        z_position : int
            The z index for the visual. (Larger numbers mean more to the front, smaller numbers mean more to the back). Defaults to 6000.
        parent_group_id : str
            This should be a valid id code for another Power BI visual. If supplied the current visual will be nested inside the parent group.
        alt_text : str
            Alternate text for the visualization can be provided as an argument. This is important for screen readers (accessibility) or if the visualization doesn't load properly.
        '''

        from powerbpy.table import _Table

        table = _Table(self,
                        visual_id=visual_id,
                            data_source=data_source,
                            variables=variables,
                            x_position=x_position,
                            y_position=y_position,
                            height=height,
                            width=width,
                            add_totals_row = add_totals_row,
                            table_title=table_title,
                            table_title_font_size=table_title_font_size,
                            column_widths=column_widths,
                            alt_text=alt_text,
                            parent_group_id=parent_group_id,
                            background_color=background_color,
                            background_color_alpha=background_color_alpha,
                            tab_order = tab_order,
                            z_position = z_position)

        self.visuals.append(table)
        return table

    # pylint: disable=too-many-arguments
    def add_shape(self,
                  *,
                  visual_id,
                 shape_type,
                 x_position,
                 y_position,
                 height,
                 width,
                 shape_rotation_angle=0,
                 #background_color="#FFFFFF",
                 # background_color_alpha=None,
                 border_width=1,
                 border_color="#2323ba",
                 fill_color="#4A90E2",
                 fill_color_alpha=None,
                 tab_order = -1001,
                 z_position = 6000,
                 parent_group_id = None,
                 alt_text="A shape"):
        '''Add a shape (rectangle, oval, arrow, etc.) to the page

        Parameters
        ----------
        visual_id: str
            Please choose a unique id to use to identify the shape.
        shape_type: str
            The Power BI shape to draw, for example "rectangle", "oval", "arrow" or "triangle".
        x_position: int
            The x coordinate of the shape's top left corner. Origin is page's top left corner.
        y_position: int
            The y coordinate of the shape's top left corner. Origin is page's top left corner.
        height: int
            Height of the shape on the page
        width: int
            Width of the shape on the page
        shape_rotation_angle: int
            How many degrees to rotate the shape. Defaults to 0.
        border_width: int
            Width of the shape's outline. Defaults to 1.
        border_color: str
            Hex code for the outline color. Defaults to "#2323ba".
        fill_color: str
            Hex code for the fill color. Defaults to "#4A90E2".
        fill_color_alpha: int
            Transparency of the fill color, between 0 and 100. Defaults to None (opaque).
        tab_order: int
            Where the visual comes in the page's keyboard navigation order: pressing Tab moves focus from visual to visual in this order, which is also the order keyboard and screen reader users meet the visuals in. Microsoft's report schema describes it as "the selection order for this visual when using keyboard (tab key) to navigate the visuals on the containing page". Lower numbers come first. Power BI Desktop numbers visuals in steps of 1000 (0, 1000, 2000, ...) and authors can change the order in View > Selection > Tab order. Defaults to -1001, which puts the visual ahead of any visual Desktop has numbered. Visuals with the same number have no documented order among themselves, so when the order matters give each visual its own increasing number, for example left to right and top to bottom.
        z_position: int
            The z index for the visual. (Larger number means more to the front.) Defaults to 6000.
        parent_group_id: str
            Optional id of a visual group to put the shape in.
        alt_text: str
            Alternate text for screen readers. Defaults to "A shape".

        Returns
        -------
        _Shape
            The shape that was added to the page.
        '''

        from powerbpy.shape import _Shape

        shape = _Shape(self,
                        visual_id=visual_id,
                            x_position=x_position,
                            y_position=y_position,
                            height=height,
                            width=width,
                            shape_type=shape_type,
                            shape_rotation_angle=shape_rotation_angle,
                            alt_text=alt_text,
                            parent_group_id=parent_group_id,
                            #background_color=background_color,
                            #background_color_alpha=background_color_alpha,
                            border_color=border_color,
                            border_width=border_width,
                            fill_color=fill_color,
                            fill_color_alpha=fill_color_alpha,
                            tab_order = tab_order,
                            z_position = z_position)

        self.visuals.append(shape)
        return shape
