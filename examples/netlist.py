"""Export the open schematic's connected netlist without activating another tab."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from eda_cli import Session


def export_netlist(session, project_uuid, page_uuid, destination):
    guard = """
    const expected = PAGE_ID;
    const project = PROJECT_ID;
    async function checkPage() {
        const page = await eda.dmt_SelectControl.getCurrentDocumentInfo();
        if (page?.uuid !== expected || page.parentProjectUuid !== project || page.documentType !== 1)
            throw new Error('Open the specified schematic page in the target session first');
    }
    """.replace("PAGE_ID", json.dumps(page_uuid)).replace("PROJECT_ID", json.dumps(project_uuid))
    data = session.invoke(guard + """
        await checkPage();
        const file = await eda.sch_ManufactureData.getNetlistFile("sample", "JLCEDA");
        if (!file || !file.size) throw new Error('Netlist export was empty');
        const payload = await file.text();
        await checkPage();
        return payload;
    """)
    netlist = json.loads(data)
    if netlist.get("projectId") != project_uuid:
        raise ValueError("Exported netlist belongs to a different project")
    components = netlist["components"]
    records = components.values() if isinstance(components, dict) else components
    nets = set()
    connected = 0
    for component in records:
        pins = component.get("pinInfoMap") or component.get("pins") or {}
        for pin in (pins.values() if isinstance(pins, dict) else pins):
            if pin.get("net"):
                nets.add(pin["net"])
                connected += 1
    if not connected:
        raise ValueError("Expected a populated schematic with connected pins")
    payload = data.encode("utf-8")
    # Exclusive creation protects earlier evidence and project files.
    with destination.open("xb") as stream:
        stream.write(payload)
    digest = hashlib.sha256(payload).hexdigest()
    if hashlib.sha256(destination.read_bytes()).hexdigest() != digest:
        raise OSError("Netlist readback differs from the editor export")
    return {"components": len(components), "connected_pins": connected,
            "nets": len(nets), "sha256": digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-uuid", required=True)
    parser.add_argument("--page-uuid", required=True)
    parser.add_argument("--session")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    session = Session.connect(args.project_uuid, args.session)
    print(json.dumps(export_netlist(session, args.project_uuid, args.page_uuid, args.output)))


if __name__ == "__main__":
    main()
