'''A generic class for Power BI visuals. Used as a base class for all subtypes of visuals'''

import json
import os

from powerbpy._helpers import check_color, check_int, check_percent, pbi_literal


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

        #from powerbpy.page import _Page

        # checks ---------------------------------------------------------
        #if not isinstance(page, _Page):
        #    raise TypeError("Visuals must be added to a specific page")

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

        # Define the generic json for the visual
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
                    "general": [
                        {
                            "properties": {
                                "altText": {
                                    "expr": {
                                        "Literal": {
                                            "Value": pbi_literal(self.alt_text)
                                            }
                                        }
                                    }}
                                    }
                                ],
                    "title": [],
                    "background": [
             {
                    "properties": {
                    "show": {
                        "expr": {
                            "Literal": {
                                "Value": "false"
                            }
                        }
                    }
                }
                }

            ]
                    } ,
                "drillFilterOtherVisuals": True
                 }

                }

        # Add a title to the visual if the user provides one
        if self.visual_title is not None:
            self.visual_json["visual"]["visualContainerObjects"]["title"].append(

                {
                    "properties": {
                        "show": {
                            "expr": {
                                "Literal": {
                                    "Value": "true"
                                }
                            }
                        },


                        "text": {
                            "expr": {
                                "Literal": {
                                    "Value": pbi_literal(self.visual_title)
                                }
                            }
                        }


                    }

                }

            )

            if self.visual_title_font_size is not None:
                self.visual_json["visual"]["visualContainerObjects"]["title"][0]["properties"]["fontSize"] = {
                            "expr": {
                                "Literal": {
                                    "Value": f"{self.visual_title_font_size}D"
                                }
                            }
                        }

        # add a background color if the user provided one
        if self.background_color is not None:
            print(f"visual id: {self.visual_id}\nbackground_color:{self.background_color}\nbackground_color_alpha: {self.background_color_alpha}\n\n")
            self.visual_json["visual"]["visualContainerObjects"]["background"].append( {
                    "properties": {
                        "show": {
                            "expr": {
                                "Literal": {
                                    "Value": "true"
                                }
                            }
                        }

                    }
                })

            self.visual_json["visual"]["visualContainerObjects"]["background"].append( {
                    "properties": {
                        "color": {
                            "solid": {
                                "color": {
                                    "expr": {
                                        "Literal": {
                                            "Value": pbi_literal(self.background_color)
                                        }
                                    }
                                }
                            }
                        },
                        "transparency": {
                            "expr": {
                                "Literal": {
                                    "Value": "0D"
                                }
                            }
                        }
                    }
                })

        if self.background_color_alpha is not None:
            print(f"visual id: {self.visual_id}\nbackground_color:{self.background_color}\nbackground_color_alpha: {self.background_color_alpha}\n\n")
            for bg_obj in self.visual_json["visual"]["visualContainerObjects"]["background"]:
                if "transparency" in bg_obj.get("properties", {}):
                    bg_obj["properties"]["transparency"]["expr"]["Literal"]["Value"] = f"{background_color_alpha}D"


        # add a fill color if the user provided one

        # Define the associated json, only when an argument if provided for fill_color or fill_color_alpha
        if (self.fill_color is not None) or (self.fill_color_alpha is not None):
            print(f"visual id: {self.visual_id}\nfill_color: {self.fill_color}\nfill_color_alpha: {self.fill_color_alpha}\n\n")
            self.visual_json["visual"]["objects"]["fill"] = [
                        {
                            "properties": {


                            "fillColor": {
              "solid": {
                "color": {
                  "expr": {
                     "Literal": {
                                            "Value": "'#3086C3'"
                                        }
                  }
                }
              }
            },

                            "transparency": {
                            "expr": {
                                "Literal": {
                                    "Value": "0D"
                                }
                            }
                        }
                                          },
          "selector": {
            "id": "default"
          }
                                          }
                                          ]


        if self.fill_color is not None:

            # add a fill argument only if fill_color is provided
            for obj in self.visual_json["visual"]["objects"]["fill"]:


                if "fillColor" in obj.get("properties"):
                    obj["properties"]["fillColor"]["solid"]["color"]["expr"]["Literal"]["Value"] =  pbi_literal(self.fill_color)


        if self.fill_color_alpha is not None:
            for bg_obj in self.visual_json["visual"]["objects"]["fill"]:

                if "transparency" in bg_obj.get("properties", {}):
                    bg_obj["properties"]["transparency"]["expr"]["Literal"]["Value"] = f"{fill_color_alpha}D"



        # Border
        if (self.border_color is not None) or (self.border_width is not None):
            print(f"visual id:{self.visual_id}\nborder color: {self.border_color}\nborder_width: {self.border_width}")
            self.visual_json["visual"]["objects"]["outline"] =  [
                        {
                            "properties": {


                                 "lineColor": {
                                    "solid": {
                                        "color": {
                                            "expr": {

                                                "Literal": {
                                            "Value": "'#2323ba'"
                                        }

                                            }
                                            }
                                            }
                                            },

                                "weight": {
                                    "expr": {
                                        "Literal": {
                                            "Value": "1D"
                                            }
                                            }
                                            }


                                            },

                                                      "selector": {
            "id": "default"
          }


                                            }
 ]





        # Border width
        if self.border_width is not None:
            for obj in self.visual_json["visual"]["objects"]["outline"]:

                # change width from default
                if "weight" in obj.get("properties", {}):
                    obj["properties"]["weight"]["expr"]["Literal"]["Value"] = f"{self.border_width}D"

        # border color
        if self.border_color is not None:
            for obj in self.visual_json["visual"]["objects"]["outline"]:

                # change width from default
                if "lineColor" in obj.get("properties", {}):
                    obj["properties"]["lineColor"]["solid"]["color"]["expr"]["Literal"]["Value"] = pbi_literal(self.border_color)








        # add the parent group id if the user supplies one
        if self.parent_group_id is not None:
            self.visual_json["parentGroupName"] = self.parent_group_id

    def _save(self):
        """Create the visual's folder and write visual.json.

        Subclasses call this last, after all their own validation, so a
        rejected visual never leaves a folder behind.
        """
        if os.path.isdir(self.new_visual_folder):
            raise ValueError('A visual with that visual_id already exists! Try using a different visual_id')
        os.makedirs(self.new_visual_folder)
        with open(self.visual_json_path, "w", encoding="utf-8") as file:
            json.dump(self.visual_json, file, indent=2)
