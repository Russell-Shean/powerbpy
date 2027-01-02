'''A generic class for Power BI visuals. Used as a base class for all subtypes of visuals'''

import json
import os

from powerbpy._helpers import check_color, check_int, check_percent
from powerbpy._pbi_json import DEFAULT_SELECTOR, object_entry, solid_color


class _Visual:

    '''A generic class for Power BI visuals. Used as a base class for all subtypes of visuals'''

    # pylint: disable=too-few-public-methods
    # pylint: disable=too-many-locals
    # pylint: disable=too-many-instance-attributes
    # pylint: disable=too-many-arguments
    # pylint: disable=import-outside-toplevel
    # pylint: disable=too-many-branches
    # pylint: disable=too-many-statements

    def __init__(self,
                 page,
                 *,
                 visual_id,
                  height,
                  width,
                  x_position,
                  y_position,

                  visual_title=None,
                  visual_title_font_size=None,
                  z_position = 6000,
                  tab_order=-1001,
                  parent_group_id = None,
                  alt_text="A generic visual",
                  background_color=None,
                  background_color_alpha=None,
                  fill_color=None,
                  fill_color_alpha=None,
                  border_width=None,
                  border_color=None
                  ):

        self.page = page
        self.dashboard = page.dashboard
        self.visual_id = visual_id
        self.visual_title = visual_title
        self.visual_title_font_size = visual_title_font_size
        self.height = height
        self.width = width
        self.x_position = x_position
        self.y_position = y_position
        self.z_position = z_position
        self.tab_order = tab_order
        self.parent_group_id = parent_group_id
        self.alt_text = alt_text
        self.background_color = background_color
        self.background_color_alpha = background_color_alpha
        self.fill_color = fill_color
        self.fill_color_alpha = fill_color_alpha
        self.border_width = border_width
        self.border_color = border_color

        # Define generic properties
        self.powerbi_schema = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/1.3.0/schema.json"
        self.visual_type = "GENERIC_VISUAL"

        # checks --------------------------------------------------------------------------------------------------------------
        # Everything is validated before anything is written to disk, so a
        # rejected visual leaves nothing behind and its visual_id can be reused.
        for arg_name, value in {"height": height, "width": width, "x_position": x_position,
                                "y_position": y_position, "z_position": z_position,
                                "tab_order": tab_order, "background_color_alpha": background_color_alpha,
                                "border_width": border_width}.items():
            check_int(arg_name, value)
        check_percent("fill_color_alpha", fill_color_alpha)
        check_percent("background_color_alpha", background_color_alpha)
        check_color("background_color", background_color)
        check_color("fill_color", fill_color)
        check_color("border_color", border_color)

        # visual id unique?
        self.new_visual_folder = os.path.join(self.page.visuals_folder, self.visual_id)
        self.visual_json_path = os.path.join(self.new_visual_folder, "visual.json")

        if os.path.isdir(self.new_visual_folder) is True:
            raise ValueError('A visual with that visual_id already exists! Try using a different visual_id')

        # The JSON every visual starts from -------------------------------------------------
        self.visual_json = {
            "$schema": self.powerbi_schema,
            "name": self.visual_id,
            "position": {
                "x": self.x_position,
                "y": self.y_position,
                "z": self.z_position,
                "height": self.height,
                "width": self.width,
                "tabOrder": self.tab_order,
            },
            "visual": {
                "visualType": self.visual_type,
                "objects": {},
                "visualContainerObjects": {
                    "general": [object_entry({"altText": self.alt_text})],
                    "title": [],
                    "background": [object_entry({"show": False})],
                },
                "drillFilterOtherVisuals": True,
            },
        }

        # Title
        if self.visual_title is not None:
            title = {"show": True, "text": self.visual_title}
            if self.visual_title_font_size is not None:
                title["fontSize"] = self.visual_title_font_size
            self.set_object("title", title, container=True)

        # Background colour: Desktop writes "show" and the colour as two entries
        if self.background_color is not None:
            background = self.visual_json["visual"]["visualContainerObjects"]["background"]
            background.append(object_entry({"show": True}))
            background.append(object_entry({"color": solid_color(self.background_color),
                                            "transparency": self.background_color_alpha or 0}))

        # Fill colour
        if self.fill_color is not None or self.fill_color_alpha is not None:
            self.set_object("fill", {"fillColor": solid_color(self.fill_color or "#3086C3"),
                                     "transparency": self.fill_color_alpha or 0},
                            selector=DEFAULT_SELECTOR)

        # Border
        if self.border_color is not None or self.border_width is not None:
            self.set_object("outline", {"lineColor": solid_color(self.border_color or "#2323ba"),
                                        "weight": self.border_width if self.border_width is not None else 1},
                            selector=DEFAULT_SELECTOR)

        # add the parent group id if the user supplies one
        if self.parent_group_id is not None:
            self.visual_json["parentGroupName"] = self.parent_group_id

    def set_object(self, name, properties, *, selector=None, container=False, append=False):
        """Set one of the visual's formatting objects.

        Parameters
        ----------
        name : str
            The object's name, for example ``"labels"`` or ``"categoryAxis"``.
        properties : dict
            Property names and values. Plain Python values (text, numbers,
            ``True``/``False``) are written as Power BI literals; values built
            with the ``powerbpy._pbi_json`` helpers (colours, fields) are used
            as they are.
        selector : dict, optional
            Which part of the visual the entry applies to, for example
            ``{"id": "default"}`` or a data selector. None applies it to the
            whole visual.
        container : bool
            False (default) for ``visual.objects`` (what the visual draws);
            True for ``visual.visualContainerObjects`` (the frame around it:
            title, background, border, header).
        append : bool
            False (default) replaces the object with this one entry; True adds
            the entry to the object's list (for objects with several entries,
            such as one per data point).

        Returns
        -------
        dict
            The entry that was added, for further changes.
        """
        objects = self.visual_json["visual"]["visualContainerObjects" if container else "objects"]
        entry = object_entry(properties, selector=selector)
        if append:
            objects.setdefault(name, []).append(entry)
        else:
            objects[name] = [entry]
        return entry

    def update_object(self, name, properties, *, selector=None, container=False):
        """Add or change properties of a formatting object, keeping the ones already set.

        Like ``set_object()``, but merges into the object's entry with this
        ``selector`` (None: the entry without one, for the whole visual):
        properties not named here stay as they are. Returns the entry.
        """
        objects = self.visual_json["visual"]["visualContainerObjects" if container else "objects"]
        entries = objects.setdefault(name, [])
        entry = next((item for item in entries if item.get("selector") == selector), None)
        if entry is None:
            entry = object_entry({}, selector=selector)
            if selector is None:
                entries.insert(0, entry)
            else:
                entries.append(entry)
        entry["properties"].update(object_entry(properties)["properties"])
        return entry

    def set_query(self, roles, *, sort_definition=None):
        """Set the fields the visual shows: ``roles`` maps each well (``"Category"``,
        ``"Y"``, ``"Values"`` ...) to a list of projections (see ``_pbi_json.projection``)."""
        query = {"queryState": {role: {"projections": projections} for role, projections in roles.items()}}
        if sort_definition is not None:
            query["sortDefinition"] = sort_definition
        self.visual_json["visual"]["query"] = query
        return query

    def _save(self):
        """Create the visual's folder and write visual.json.

        Subclasses call this last, after all their own validation, so a
        rejected visual never leaves a folder behind.
        """
        if os.path.isdir(self.new_visual_folder):
            raise ValueError('A visual with that visual_id already exists! Try using a different visual_id')
        os.makedirs(self.new_visual_folder)
        self._rewrite()

    def _rewrite(self):
        """Write visual.json again after a change (used by setters such as set_legend())."""
        with open(self.visual_json_path, "w", encoding="utf-8") as file:
            json.dump(self.visual_json, file, indent=2)
