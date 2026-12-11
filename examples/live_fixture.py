"""Run a live regression on a newly generated, headless local project."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import time

from cli_fixture import create_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import eda_cli


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


@contextmanager
def editor(path):
    # Only the session we just created is eligible for any edit or close.
    info = eda_cli._run(["open", "--headless", "true", "--path", str(path)], 45)
    sid = info["sessionId"]
    require(info.get("headless") is True and Path(info["path"]).resolve() == path, "fixture path mismatch")
    try:
        deadline = time.monotonic() + 40
        project = None
        while not project and time.monotonic() < deadline:
            project = eda_cli._invoke(sid, "return await eda.dmt_Project.getCurrentProjectInfo();", 15)
            if not project:
                time.sleep(0.25)
        require(project and project.get("friendlyName") == path.stem, "fixture project mismatch")
        yield eda_cli.Session.connect(project["uuid"], sid)
    finally:
        eda_cli._run(["session", "close", "--destroy", "true", "--session", sid], 45)


def open_document(session, doc):
    tab = session.invoke("return await eda.dmt_EditorControl.openDocument(%s);" % json.dumps(doc))
    ready = session.invoke("return await eda.dmt_EditorControl.waitForDocumentReady(%s);" % json.dumps(tab))
    require(ready is True, "fixture document did not become ready")


def checked(session, doc, code):
    return session.invoke("if ((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid !== %s) "
                          "throw Error('fixture document mismatch');\n" % json.dumps(doc) + code)


SCHEMATIC_SEED = """
const device = (await eda.lib_Device.search('C25804')).find(d => d.supplierId === 'C25804');
if (!device) throw Error('public resistor C25804 unavailable');
const points = [];
for (const [i, x] of [400, 600].entries()) {
    const part = await eda.sch_PrimitiveComponent.create(device, x, 350);
    await eda.sch_PrimitiveComponent.modify(part.getState_PrimitiveId(), {designator: 'R' + (i + 1)});
    const pins = await part.getAllPins();
    const pin = pins.find(p => p.getState_PinNumber() === (i === 0 ? '2' : '1'));
    points.push(pin.getState_X(), pin.getState_Y());
}
if (!await eda.sch_PrimitiveWire.create(points, 'NET_A')) throw Error('wire was not created');
return await eda.sch_Document.save();
"""

SCHEMATIC_READ = """
const consistent = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs: 30000});
if (!consistent.ok) throw Error('schematic did not stabilize');
const f = await eda.sch_ManufactureData.getNetlistFile('fixture', 'JLCEDA');
const netlist = JSON.parse(await f.text());
const parts = (await eda.sch_PrimitiveComponent.getAll()).filter(c => /^R[12]$/.test(c.getState_Designator()));
const wires = await eda.sch_PrimitiveWire.getAll();
const labels = await eda.sch_PrimitiveAttribute.getAll(wires[0].getState_PrimitiveId());
return {
    netlist,
    parts: Object.fromEntries(parts.map(c => [c.getState_Designator(), [c.getState_X(), c.getState_Y()]])),
    wires: wires.map(w => w.getState_Line()),
    netLabels: labels.filter(a => a.getState_Value() === 'NET_A').map(a => [a.getState_X(), a.getState_Y()])
};
"""

SCHEMATIC_MOVE = """
const [wire] = await eda.sch_PrimitiveWire.getAll();
const line = wire.getState_Line();
const label = (await eda.sch_PrimitiveAttribute.getAll(wire.getState_PrimitiveId()))
    .find(a => a.getState_Value() === 'NET_A');
if (!label) throw Error('fixture net label missing');
const labelX = label.getState_X(), labelY = label.getState_Y();
const parts = (await eda.sch_PrimitiveComponent.getAll()).filter(c => /^R[12]$/.test(c.getState_Designator()));
if (parts.length !== 2 || line.length !== 4) throw Error('unexpected seed geometry');
for (const part of parts) {
    await eda.sch_PrimitiveComponent.modify(part.getState_PrimitiveId(),
        {x: part.getState_X() + 50, y: part.getState_Y() + 40});
}
await eda.sch_PrimitiveWire.modify(wire.getState_PrimitiveId(),
    {line: line.map((value, i) => value + (i % 2 === 0 ? 50 : 40)), net: wire.getState_Net()});
const updatedLabel = (await eda.sch_PrimitiveAttribute.getAll(wire.getState_PrimitiveId()))
    .find(a => a.getState_Value() === 'NET_A');
await eda.sch_PrimitiveAttribute.modify(updatedLabel.getState_PrimitiveId(), {x: labelX + 50, y: labelY + 40});
return await eda.sch_Document.save();
"""

PCB_SEED = """
const line = await eda.pcb_PrimitiveLine.create('NET_A', 1, 200, 200, 400, 200, 10);
const via = await eda.pcb_PrimitiveVia.create('NET_A', 400, 200, 12, 26);
if (!line || !via) throw Error('line or via was not created');
return await eda.pcb_Document.save();
"""

PCB_READ = """
return {
    drc: await eda.pcb_Drc.check(true, false, true),
    lines: (await eda.pcb_PrimitiveLine.getAll()).map(l => [
        l.getState_Net(), l.getState_Layer(), l.getState_StartX(), l.getState_StartY(),
        l.getState_EndX(), l.getState_EndY(), l.getState_LineWidth()]),
    vias: (await eda.pcb_PrimitiveVia.getAll()).map(v => [
        v.getState_Net(), v.getState_X(), v.getState_Y(), v.getState_HoleDiameter(),
        v.getState_Diameter(), v.getState_ViaType()])
};
"""


def wire_points(lines):
    require(len(lines) == 1 and len(lines[0]) == 4, "expected one straight wire")
    x1, y1, x2, y2 = lines[0]
    return sorted([(x1, y1), (x2, y2)])


def check_pin_map(netlist):
    components = list(netlist["components"].values())
    require(len(components) == 2, "expected two netlisted components")
    actual = {}
    for component in components:
        name = component["props"]["Designator"]
        actual[name] = {str(n): p["net"] for n, p in component["pinInfoMap"].items()}
    require(actual == {"R1": {"1": "", "2": "NET_A"}, "R2": {"1": "NET_A", "2": ""}},
            "expected NET_A to join R1.2 with R2.1")


def validate_schematic(before, after):
    check_pin_map(before["netlist"])
    check_pin_map(after["netlist"])
    require(before["netlist"] == after["netlist"], "complete exported netlists differ")
    require(before["parts"] == {"R1": [400, 350], "R2": [600, 350]}, "unexpected baseline anchors")
    require(after["parts"] == {"R1": [450, 390], "R2": [650, 390]}, "saved anchors differ")
    require(wire_points(before["wires"]) == [(420, 350), (580, 350)], "unexpected baseline wire")
    require(wire_points(after["wires"]) == [(470, 390), (630, 390)], "saved wire differs")
    require(len(before["netLabels"]) == 1, "expected a single label")
    x, y = before["netLabels"][0]
    require(after["netLabels"] == [[x + 50, y + 40]], "saved label differs")


def validate_pcb(before, after):
    require(before == {"drc": [], "lines": [], "vias": []}, "unclean fixture baseline")
    require(after["drc"] == [], "PCB DRC changed: " + str(after["drc"]))
    require(after["lines"] == [["NET_A", 1, 200, 200, 400, 200, 10]], "saved track differs")
    require(after["vias"] == [["NET_A", 400, 200, 12, 26, 0]], "saved through via differs")


def persisted(path, case):
    file = (path.parent / "pcb" / "Routing.epcb2" if case == "pcb" else
            path.parent / "sch" / "Circuit" / "Signals.esch2")
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        by_type = {}
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            header, data = line.rstrip("|").split("||", 1)
            h = json.loads(header)
            by_type.setdefault(h["type"], {})[h.get("id")] = json.loads(data)
        if case == "pcb":
            if any(x.get("netName") == "NET_A" for x in by_type.get("VIA", {}).values() if x):
                return
        elif any(x.get("x") == 450 and x.get("y") == 390 for x in by_type.get("COMPONENT", {}).values() if x):
            return
        time.sleep(0.25)
    raise RuntimeError("expected saved geometry did not appear on disk")


def run(case):
    path, page, pcb = create_fixture()
    doc = page if case == "schematic" else pcb
    print("Fixture:", path, file=sys.stderr, flush=True)
    with editor(path) as session:
        open_document(session, doc)
        if case == "schematic":
            require(checked(session, doc, SCHEMATIC_SEED) is True, "seed save failed")
            before = checked(session, doc, SCHEMATIC_READ)
            check_pin_map(before["netlist"])
            require(checked(session, doc, SCHEMATIC_MOVE) is True, "move save failed")
            validate_schematic(before, checked(session, doc, SCHEMATIC_READ))
        else:
            before = checked(session, doc, PCB_READ)
            require(before == {"drc": [], "lines": [], "vias": []}, "fixture is not empty")
            require(checked(session, doc, PCB_SEED) is True, "PCB save failed")
            validate_pcb(before, checked(session, doc, PCB_READ))
        persisted(path, case)
    # A new render reads the project that was actually written to disk.
    with editor(path) as reopened:
        open_document(reopened, doc)
        if case == "schematic":
            validate_schematic(before, checked(reopened, doc, SCHEMATIC_READ))
        else:
            validate_pcb(before, checked(reopened, doc, PCB_READ))
    return {"case": case, "passed": True, "reopened": True, "fixture": str(path)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["schematic", "pcb"])
    print(json.dumps(run(parser.parse_args().case), ensure_ascii=False))
