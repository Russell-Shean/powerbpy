"""Checks that a generated Power BI project (.pbip folder) is internally valid.

Every ``check_*`` function takes the project folder and returns a list of
human-readable problems. An empty list means the check passed. Keeping the
checks separate lets the tests mark a single known bug as ``xfail`` without
hiding every other check.

These checks only read files. They do not need Power BI.
"""

import json
import re
import uuid
from functools import lru_cache
from pathlib import Path

import jsonschema
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT7

SCHEMA_DIR = Path(__file__).parent / "schemas"
SCHEMA_BASE = "https://developer.microsoft.com/json-schemas/"

PAGE_WIDTH = 1280
PAGE_HEIGHT = 720

JSON_SUFFIXES = {".json", ".platform", ".pbir", ".pbip", ".pbism"}


# ---------------------------------------------------------------------------
# Loading helpers
# ---------------------------------------------------------------------------

def load_json(path):
    """Load a JSON file, tolerating a UTF-8 byte order mark."""
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def project_parts(project):
    """Return the report folder, semantic model folder and report name."""
    project = Path(project)
    name = project.name
    return project / f"{name}.Report", project / f"{name}.SemanticModel", name


def report_definition_files(project):
    """Yield every JSON-like file in the report and model folders."""
    for path in sorted(Path(project).rglob("*")):
        if not path.is_file() or (path.suffix not in JSON_SUFFIXES and path.name != ".platform"):
            continue
        # Registered resources and themes are user data, not report definitions.
        if "StaticResources" in path.parts:
            continue
        yield path


def iter_visuals(project):
    """Yield (page_id, visual_folder, visual_json) for every visual."""
    report, _, _ = project_parts(project)
    pages = report / "definition" / "pages"
    for visual_json in sorted(pages.glob("*/visuals/*/visual.json")):
        yield visual_json.parents[2].name, visual_json.parent, load_json(visual_json)


def walk(node):
    """Yield every dict nested anywhere inside a JSON value."""
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item)


# ---------------------------------------------------------------------------
# JSON schema validation
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _schema_registry():
    resources = {}
    for path in SCHEMA_DIR.rglob("schema*.json"):
        url = SCHEMA_BASE + path.relative_to(SCHEMA_DIR).as_posix()
        resources[url] = Resource.from_contents(load_json(path), default_specification=DRAFT7)
    return resources, Registry().with_resources(resources.items())


def check_json_schemas(project):
    """Validate every file that declares a ``$schema`` against the cached schema."""
    resources, registry = _schema_registry()
    problems = []
    for path in report_definition_files(project):
        data = load_json(path)
        schema_url = data.get("$schema") if isinstance(data, dict) else None
        if not schema_url:
            continue
        rel = path.relative_to(project).as_posix()
        if schema_url not in resources:
            problems.append(
                f"{rel}: schema {schema_url} is not cached; run tests/schemas/download_schemas.py"
            )
            continue
        schema = resources[schema_url].contents
        validator = jsonschema.validators.validator_for(schema)(schema, registry=registry)
        for error in validator.iter_errors(data):
            problems.append(f"{rel}: {error.json_path}: {error.message[:300]}")
    return problems


# ---------------------------------------------------------------------------
# TMDL parsing
# ---------------------------------------------------------------------------

_NAME = r"(?:'(?:[^']|'')+'|[^\s=']+)"


def unquote_tmdl_name(name):
    """Turn a TMDL object name into its plain form (``'a b'`` -> ``a b``)."""
    name = name.strip()
    if len(name) >= 2 and name[0] == "'" and name[-1] == "'":
        return name[1:-1].replace("''", "'")
    return name


def parse_tmdl_tables(project):
    """Return ``{table_name: {"columns": set, "measures": set, "lineageTag": str, "file": Path}}``."""
    _, model, _ = project_parts(project)
    tables = {}
    for path in sorted((model / "definition" / "tables").glob("*.tmdl")):
        info = {"columns": set(), "measures": set(), "lineageTag": None, "file": path}
        table_name = None
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            depth = len(line) - len(line.lstrip("\t"))
            text = line.strip()
            if depth == 0 and text.startswith("table "):
                table_name = unquote_tmdl_name(text[len("table "):])
            elif depth == 1 and text.startswith("lineageTag:") and info["lineageTag"] is None:
                info["lineageTag"] = text.split(":", 1)[1].strip()
            elif depth == 1:
                match = re.match(rf"^(column|measure)\s+({_NAME})", text)
                if match:
                    kind = "columns" if match.group(1) == "column" else "measures"
                    info[kind].add(unquote_tmdl_name(match.group(2)))
        tables[table_name] = info
    return tables


def parse_model_refs(project):
    """Return the table names listed as ``ref table`` in model.tmdl."""
    _, model, _ = project_parts(project)
    text = (model / "definition" / "model.tmdl").read_text(encoding="utf-8")
    return [unquote_tmdl_name(m) for m in re.findall(rf"^ref table ({_NAME})\s*$", text, flags=re.MULTILINE)]


def check_tmdl_syntax(project):  # pylint: disable=too-many-locals, too-many-branches
    """Check indentation, quoting and lineage tags in every .tmdl file."""
    _, model, _ = project_parts(project)
    problems = []
    all_tags = {}
    for path in sorted((model / "definition").rglob("*.tmdl")):
        rel = path.relative_to(project).as_posix()
        expression_depth = None  # inside a multi-line M/DAX expression
        in_fence = False
        previous_depth = 0
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            stripped = line.lstrip("\t")
            depth = len(line) - len(stripped)
            where = f"{rel}:{number}"
            text = stripped.rstrip()
            if in_fence:
                if text.endswith("```"):
                    in_fence = False
                    expression_depth = None
                previous_depth = depth
                continue
            if expression_depth is not None and depth > expression_depth:
                previous_depth = depth
                continue
            expression_depth = None
            if stripped.startswith(" "):
                problems.append(f"{where}: indented with spaces, TMDL needs tabs")
            if depth > previous_depth + 1:
                problems.append(f"{where}: indentation jumps from {previous_depth} to {depth} tabs")
            match = re.match(r"^(table|column|measure|partition)\s+(.*?)(\s*=.*)?$", text)
            if match:
                name = match.group(2)
                if not re.fullmatch(_NAME, name):
                    problems.append(f"{where}: {match.group(1)} name {name!r} must be quoted")
            if text.startswith("lineageTag:"):
                tag = text.split(":", 1)[1].strip()
                try:
                    uuid.UUID(tag)
                except ValueError:
                    problems.append(f"{where}: lineageTag {tag!r} is not a UUID")
                if tag in all_tags:
                    problems.append(f"{where}: lineageTag {tag} already used at {all_tags[tag]}")
                all_tags[tag] = where
            if text.endswith("```"):
                in_fence = True
                expression_depth = depth
            elif text.endswith("="):
                expression_depth = depth
            previous_depth = depth
    return problems


# ---------------------------------------------------------------------------
# Cross-file integrity checks
# ---------------------------------------------------------------------------

def check_project_paths(project):
    """The .pbip and definition.pbir paths must point at existing folders."""
    project = Path(project)
    report, model, name = project_parts(project)
    problems = []
    pbip = load_json(project / f"{name}.pbip")
    for artifact in pbip.get("artifacts", []):
        target = project / artifact["report"]["path"]
        if not target.is_dir():
            problems.append(f".pbip report path {artifact['report']['path']} does not exist")
    pbir = load_json(report / "definition.pbir")
    by_path = pbir["datasetReference"]["byPath"]["path"]
    if (report / by_path).resolve() != model.resolve():
        problems.append(f"definition.pbir points at {by_path}, not the semantic model folder")
    return problems


def check_logical_ids(project):
    """Report and model .platform files need distinct UUIDs and the report's name."""
    report, model, name = project_parts(project)
    problems = []
    ids = {}
    for label, folder in (("report", report), ("semantic model", model)):
        platform = load_json(folder / ".platform")
        logical_id = platform["config"]["logicalId"]
        try:
            uuid.UUID(logical_id)
        except ValueError:
            problems.append(f"{label} logicalId {logical_id!r} is not a UUID")
        ids[label] = logical_id
        if platform["metadata"]["displayName"] != name:
            problems.append(
                f"{label} .platform displayName is {platform['metadata']['displayName']!r}, expected {name!r}"
            )
    if ids["report"] == ids["semantic model"]:
        problems.append("report and semantic model share the same logicalId")
    return problems


def check_pages(project):
    """pageOrder, page folders and page.json names must agree."""
    report, _, _ = project_parts(project)
    pages_dir = report / "definition" / "pages"
    pages = load_json(pages_dir / "pages.json")
    order = pages.get("pageOrder", [])
    folders = sorted(p.name for p in pages_dir.iterdir() if p.is_dir())
    problems = []
    if len(order) != len(set(order)):
        problems.append(f"pageOrder has duplicates: {order}")
    for page_id in order:
        if page_id not in folders:
            problems.append(f"pageOrder lists {page_id} but there is no folder for it")
    for folder in folders:
        if folder not in order:
            problems.append(f"page folder {folder} is missing from pageOrder")
        page_json = pages_dir / folder / "page.json"
        if not page_json.exists():
            problems.append(f"page folder {folder} has no page.json")
        elif load_json(page_json)["name"] != folder:
            problems.append(f"{folder}/page.json name does not match its folder")
    if order and pages.get("activePageName") not in order:
        problems.append(f"activePageName {pages.get('activePageName')!r} is not a page")
    return problems


def check_visual_names(project):
    """visual.json ``name`` must match its folder and be unique on the page."""
    problems = []
    seen = {}
    for page_id, folder, visual in iter_visuals(project):
        if visual.get("name") != folder.name:
            problems.append(f"{page_id}/{folder.name}: name is {visual.get('name')!r}")
        key = (page_id, visual.get("name"))
        if key in seen:
            problems.append(f"{page_id}: duplicate visual name {visual.get('name')}")
        seen[key] = True
    return problems


def _field_refs(visual):
    """Yield (kind, entity, property) for every model field a visual uses."""
    aliases = {}
    for node in walk(visual):
        for source in node.get("From", []) if isinstance(node.get("From"), list) else []:
            if "Name" in source and "Entity" in source:
                aliases[source["Name"]] = source["Entity"]
    for node in walk(visual):
        for kind in ("Column", "Measure"):
            field = node.get(kind)
            if not isinstance(field, dict) or "Property" not in field:
                continue
            source_ref = field.get("Expression", {}).get("SourceRef", {})
            entity = source_ref.get("Entity") or aliases.get(source_ref.get("Source"))
            yield kind, entity, field["Property"]


def check_field_references(project):
    """Every table, column and measure a visual uses must exist in the model."""
    tables = parse_tmdl_tables(project)
    problems = []
    for page_id, folder, visual in iter_visuals(project):
        for kind, entity, prop in _field_refs(visual):
            where = f"{page_id}/{folder.name}"
            if entity not in tables:
                problems.append(f"{where}: uses table {entity!r}, which is not in the model")
                continue
            bucket = "columns" if kind == "Column" else "measures"
            if prop not in tables[entity][bucket]:
                problems.append(f"{where}: {kind.lower()} {entity}[{prop}] does not exist")
    return problems


def check_resources(project):
    """Registered resources must be listed in report.json and exist on disk."""
    report, _, _ = project_parts(project)
    report_json = load_json(report / "definition" / "report.json")
    resource_dir = report / "StaticResources" / "RegisteredResources"
    registered = set()
    problems = []
    for package in report_json.get("resourcePackages", []):
        if package["name"] != "RegisteredResources":
            continue
        for item in package.get("items", []):
            if item["name"] in registered:
                problems.append(f"resource {item['name']} is registered more than once")
            registered.add(item["name"])
            if not (resource_dir / item["path"]).is_file():
                problems.append(f"registered resource {item['path']} is missing from disk")
    page_files = list((report / "definition" / "pages").rglob("*.json"))
    for path in page_files:
        for node in walk(load_json(path)):
            item = node.get("ResourcePackageItem")
            if isinstance(item, dict) and item.get("ItemName") not in registered:
                problems.append(
                    f"{path.relative_to(project).as_posix()}: uses resource "
                    f"{item.get('ItemName')!r}, which report.json does not register"
                )
    return problems


def check_navigation(project):
    """Page navigation buttons must point at pages that exist."""
    report, _, _ = project_parts(project)
    order = load_json(report / "definition" / "pages" / "pages.json").get("pageOrder", [])
    problems = []
    for page_id, folder, visual in iter_visuals(project):
        for node in walk(visual):
            section = node.get("navigationSection")
            if isinstance(section, dict):
                target = section["expr"]["Literal"]["Value"].strip("'")
                if target not in order:
                    problems.append(f"{page_id}/{folder.name}: navigates to missing page {target}")
    return problems


def check_visual_bounds(project):
    """Top-level visuals must sit inside their page."""
    report, _, _ = project_parts(project)
    problems = []
    for page_id, folder, visual in iter_visuals(project):
        if visual.get("parentGroupName"):
            continue  # child positions are relative to their group
        page = load_json(report / "definition" / "pages" / page_id / "page.json")
        width, height = page.get("width", PAGE_WIDTH), page.get("height", PAGE_HEIGHT)
        pos = visual["position"]
        right, bottom = pos["x"] + pos["width"], pos["y"] + pos["height"]
        if pos["x"] < 0 or pos["y"] < 0 or right > width or bottom > height:
            problems.append(
                f"{page_id}/{folder.name}: spans x {pos['x']}-{right}, y {pos['y']}-{bottom} "
                f"on a {width}x{height} page"
            )
    return problems


def check_group_children(project):
    """Every parentGroupName must name a group visual on the same page."""
    groups = {}
    children = []
    for page_id, folder, visual in iter_visuals(project):
        if "visualGroup" in visual:
            groups.setdefault(page_id, set()).add(visual["name"])
        if visual.get("parentGroupName"):
            children.append((page_id, folder.name, visual["parentGroupName"]))
    return [
        f"{page_id}/{name}: parent group {parent} does not exist"
        for page_id, name, parent in children
        if parent not in groups.get(page_id, set())
    ]


def check_model_refs(project):
    """``ref table`` entries in model.tmdl and table files must match one-to-one."""
    tables = set(parse_tmdl_tables(project))
    refs = parse_model_refs(project)
    problems = [f"model.tmdl refs table {ref!r}, which has no table file" for ref in refs if ref not in tables]
    problems += [f"table {t!r} is not referenced from model.tmdl" for t in sorted(tables) if t not in refs]
    if len(refs) != len(set(refs)):
        problems.append(f"model.tmdl references a table twice: {refs}")
    return problems


def check_diagram_layout(project):
    """diagramLayout.json nodes must match the tables and their lineage tags."""
    _, model, _ = project_parts(project)
    tables = parse_tmdl_tables(project)
    layout = load_json(model / "diagramLayout.json")
    problems = []
    for node in layout["diagrams"][0]["nodes"]:
        name = node["nodeIndex"]
        if name not in tables:
            problems.append(f"diagram node {name!r} has no table")
        elif tables[name]["lineageTag"] != node["nodeLineageTag"]:
            problems.append(f"diagram node {name!r} lineage tag does not match its table")
    return problems


_TEXT_LITERAL = re.compile(r"^'(?:[^']|'')*'$")


def check_literals(project):
    """Quoted Literal values must be well formed (inner ``'`` doubled)."""
    report, _, _ = project_parts(project)
    problems = []
    for path in sorted((report / "definition").rglob("*.json")):
        for node in walk(load_json(path)):
            literal = node.get("Literal")
            if not isinstance(literal, dict) or not isinstance(literal.get("Value"), str):
                continue
            value = literal["Value"]
            if value.startswith("'") and not _TEXT_LITERAL.match(value):
                problems.append(f"{path.relative_to(project).as_posix()}: malformed literal {value!r}")
    return problems


def check_model_best_practices(project):  # pylint: disable=too-many-locals
    """The two Best Practice Analyzer rules that fail CI, checked locally.

    - numeric columns must use ``summarizeBy: none``
    - every measure must have a ``formatString``
    """
    _, model, _ = project_parts(project)
    problems = []
    for path in sorted((model / "definition" / "tables").glob("*.tmdl")):
        properties = {}  # properties of the current column or measure
        in_object = False
        objects = []
        for line in path.read_text(encoding="utf-8").splitlines():
            depth = len(line) - len(line.lstrip("\t"))
            text = line.strip()
            match = re.match(rf"^(column|measure)\s+({_NAME})", text) if depth == 1 else None
            if match:
                properties = {}
                in_object = True
                objects.append((match.group(1), unquote_tmdl_name(match.group(2)), properties))
            elif depth == 1 and text:
                in_object = False
            elif in_object and depth == 2 and ":" in text and not text.startswith("annotation"):
                key, value = text.split(":", 1)
                properties[key.strip()] = value.strip()
        for kind, name, props in objects:
            where = f"{path.name}: {kind} {name!r}"
            if kind == "column" and props.get("dataType") in ("int64", "double", "decimal") \
                    and props.get("summarizeBy", "none") != "none":
                problems.append(f"{where} summarizes by {props['summarizeBy']}; use none")
            if kind == "measure" and not props.get("formatString"):
                problems.append(f"{where} has no formatString")
    return problems


ALL_CHECKS = {
    "model_best_practices": check_model_best_practices,
    "literals": check_literals,
    "json_schemas": check_json_schemas,
    "tmdl_syntax": check_tmdl_syntax,
    "project_paths": check_project_paths,
    "logical_ids": check_logical_ids,
    "pages": check_pages,
    "visual_names": check_visual_names,
    "field_references": check_field_references,
    "resources": check_resources,
    "navigation": check_navigation,
    "visual_bounds": check_visual_bounds,
    "group_children": check_group_children,
    "model_refs": check_model_refs,
    "diagram_layout": check_diagram_layout,
}


def all_problems(project):
    """Run every check and return ``{check_name: problems}`` for failing checks."""
    results = {name: check(project) for name, check in ALL_CHECKS.items()}
    return {name: problems for name, problems in results.items() if problems}


def check_file_schema(path):
    """Validate a single JSON file against its ``$schema``; return problems."""
    resources, registry = _schema_registry()
    data = load_json(path)
    schema_url = data.get("$schema")
    if schema_url not in resources:
        return [f"{path}: schema {schema_url} is not cached"]
    schema = resources[schema_url].contents
    validator = jsonschema.validators.validator_for(schema)(schema, registry=registry)
    return [f"{error.json_path}: {error.message[:300]}" for error in validator.iter_errors(data)]
