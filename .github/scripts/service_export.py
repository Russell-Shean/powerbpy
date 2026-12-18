"""Deploy a .pbip project to a throwaway Fabric workspace and export its pages as PNGs.

Used by the "Power BI service export" workflow. Steps:

1. create a temporary workspace on the given capacity
2. deploy the semantic model and report with fabric-cicd
3. call the Power BI Export To File API (format PNG) and save one PNG per page
4. delete the workspace (always, unless --keep-workspace)

Credentials come from the environment: FABRIC_TENANT_ID, FABRIC_CLIENT_ID and
FABRIC_CLIENT_SECRET for a service principal that may use Fabric APIs and
create workspaces. Export To File needs Premium, Embedded or Fabric (F SKU)
capacity; Premium Per User is not supported.

Limitation: powerbpy's CSV tables read local files, which the service cannot
reach without a gateway, so the model is not refreshed and data visuals may
render empty or with an error. The export still checks that the report
deploys and that every page renders.
"""

# pylint: disable=import-error

import argparse
import io
import os
import sys
import time
import uuid
import zipfile
from pathlib import Path

import requests
from azure.identity import ClientSecretCredential
from fabric_cicd import FabricWorkspace, publish_all_items

FABRIC_API = "https://api.fabric.microsoft.com/v1"
POWERBI_API = "https://api.powerbi.com/v1.0/myorg"
FABRIC_SCOPE = "https://api.fabric.microsoft.com/.default"
POWERBI_SCOPE = "https://analysis.windows.net/powerbi/api/.default"
EXPORT_TIMEOUT_SECONDS = 900


def headers(credential, scope):
    """Bearer-token headers for ``scope``."""
    return {"Authorization": f"Bearer {credential.get_token(scope).token}"}


def create_workspace(credential, capacity_id):
    """Create a uniquely named workspace and return its id."""
    name = f"powerbpy-ci-{uuid.uuid4().hex[:8]}"
    response = requests.post(f"{FABRIC_API}/workspaces", timeout=60,
                             headers=headers(credential, FABRIC_SCOPE),
                             json={"displayName": name, "capacityId": capacity_id})
    response.raise_for_status()
    workspace_id = response.json()["id"]
    print(f"Created workspace {name} ({workspace_id})")
    return workspace_id


def delete_workspace(credential, workspace_id):
    """Delete the temporary workspace."""
    response = requests.delete(f"{FABRIC_API}/workspaces/{workspace_id}", timeout=60,
                               headers=headers(credential, FABRIC_SCOPE))
    print(f"Deleted workspace {workspace_id}: HTTP {response.status_code}")


def find_report_id(credential, workspace_id, report_name):
    """Return the id of the deployed report called ``report_name``."""
    response = requests.get(f"{POWERBI_API}/groups/{workspace_id}/reports", timeout=60,
                            headers=headers(credential, POWERBI_SCOPE))
    response.raise_for_status()
    for report in response.json()["value"]:
        if report["name"] == report_name:
            return report["id"]
    raise RuntimeError(f"report {report_name} was not deployed")


def export_pngs(credential, workspace_id, report_id, out_dir):
    """Export every page as PNG into ``out_dir``."""
    base = f"{POWERBI_API}/groups/{workspace_id}/reports/{report_id}"
    response = requests.post(f"{base}/ExportTo", timeout=60, json={"format": "PNG"},
                             headers=headers(credential, POWERBI_SCOPE))
    response.raise_for_status()
    export_id = response.json()["id"]

    deadline = time.time() + EXPORT_TIMEOUT_SECONDS
    while True:
        status = requests.get(f"{base}/exports/{export_id}", timeout=60,
                              headers=headers(credential, POWERBI_SCOPE))
        status.raise_for_status()
        state = status.json()["status"]
        print(f"Export {export_id}: {state} {status.json().get('percentComplete', '')}%")
        if state == "Succeeded":
            break
        if state == "Failed" or time.time() > deadline:
            raise RuntimeError(f"export did not succeed: {status.json()}")
        time.sleep(int(status.headers.get("Retry-After", "10")))

    file = requests.get(f"{base}/exports/{export_id}/file", timeout=300,
                        headers=headers(credential, POWERBI_SCOPE))
    file.raise_for_status()
    out_dir.mkdir(parents=True, exist_ok=True)
    if zipfile.is_zipfile(io.BytesIO(file.content)):
        with zipfile.ZipFile(io.BytesIO(file.content)) as archive:
            archive.extractall(out_dir)
    else:  # a single-page report comes back as one PNG
        (out_dir / "page.png").write_bytes(file.content)
    print(f"Saved: {sorted(p.name for p in out_dir.iterdir())}")


def main():
    """Parse arguments and run the deploy-export-delete cycle."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, help="the .pbip project folder")
    parser.add_argument("--out", required=True, help="folder for the exported PNGs")
    parser.add_argument("--capacity-id", required=True)
    parser.add_argument("--keep-workspace", action="store_true")
    args = parser.parse_args()

    project = Path(args.project).resolve()
    credential = ClientSecretCredential(os.environ["FABRIC_TENANT_ID"],
                                        os.environ["FABRIC_CLIENT_ID"],
                                        os.environ["FABRIC_CLIENT_SECRET"])
    workspace_id = create_workspace(credential, args.capacity_id)
    try:
        workspace = FabricWorkspace(workspace_id=workspace_id,
                                    repository_directory=str(project),
                                    item_type_in_scope=["SemanticModel", "Report"],
                                    token_credential=credential)
        publish_all_items(workspace)
        report_id = find_report_id(credential, workspace_id, project.name)
        export_pngs(credential, workspace_id, report_id, Path(args.out))
    finally:
        if not args.keep_workspace:
            delete_workspace(credential, workspace_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
