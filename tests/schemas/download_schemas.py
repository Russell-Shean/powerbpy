"""Download Microsoft's Fabric/Power BI JSON schemas used by powerbpy output.

The schemas are cached in this folder so the test suite can validate generated
files without network access. Every ``$ref`` that points at another remote
schema is followed, so the cache is self-contained.

Usage (from the repo root)::

    python tests/schemas/download_schemas.py

Re-run it when powerbpy starts emitting a new ``$schema`` URL. The test suite
fails with a clear message when a generated file uses a schema that is not
cached.
"""

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

SCHEMA_DIR = Path(__file__).parent
BASE = "https://developer.microsoft.com/json-schemas/"

# Every $schema URL powerbpy writes (or copies from its template).
ROOT_SCHEMAS = [
    "fabric/gitIntegration/platformProperties/2.0.0/schema.json",
    "fabric/item/report/definition/page/1.2.0/schema.json",
    "fabric/item/report/definition/pagesMetadata/1.0.0/schema.json",
    "fabric/item/report/definition/report/1.2.0/schema.json",
    "fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
    "fabric/item/report/definition/visualContainer/1.3.0/schema.json",
    "fabric/item/report/definition/visualContainer/2.3.0/schema.json",
    "fabric/item/report/definition/visualContainer/2.4.0/schema.json",
]


def url_to_path(url):
    """Map a schema URL to its cache file path."""
    if not url.startswith(BASE):
        raise ValueError(f"Unexpected schema host: {url}")
    return SCHEMA_DIR / url[len(BASE):]


def find_refs(node):
    """Yield every $ref string in a JSON document."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                yield value
            else:
                yield from find_refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from find_refs(item)


def main():
    """Download all root schemas and everything they reference."""
    queue = [BASE + s for s in ROOT_SCHEMAS]
    seen = set()
    while queue:
        url = queue.pop()
        if url in seen:
            continue
        seen.add(url)
        with urllib.request.urlopen(url, timeout=30) as response:  # nosec - fixed Microsoft host
            data = json.loads(response.read().decode("utf-8-sig"))
        path = url_to_path(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"saved {path.relative_to(SCHEMA_DIR)}")
        for ref in find_refs(data):
            target = ref.split("#", 1)[0]
            if not target:
                continue
            absolute = urllib.parse.urljoin(url, target)
            if absolute.startswith(BASE):
                queue.append(absolute)
    print(f"{len(seen)} schemas cached")
    return 0


if __name__ == "__main__":
    sys.exit(main())
