"""Create an isolated temporary fixture. Source documents contain only an empty board and page."""
import json
import tempfile
import time
import uuid
from pathlib import Path


def create_fixture():
    root = Path(tempfile.mkdtemp(prefix="eda-cli-fixture-"))
    board, schematic, page, pcb, client = (uuid.uuid4().hex[:16] for _ in range(5))
    now = int(time.time() * 1000)
    file = root / (root.name + ".eprj3")
    profile = {
        "boards": {board: {"uuid": board, "title": "Fixture", "zIndex": 1}},
        "schematics": {schematic: {"uuid": schematic, "name": "Circuit", "board": board}},
        "sheets": {page: {"uuid": page, "title": "Signals", "schematic_uuid": schematic, "zIndex": 1}},
        "pcbs": {pcb: {"uuid": pcb, "title": "Routing", "board": board}},
        "panels": {}, "simSchematics": {}, "simSheets": {}, "blockSymbols": {},
    }
    file.write_text(json.dumps({"name": root.name, "format": "folder", "profile": profile}), encoding="utf-8")
    for name, kind, doc_id, meta in [
        ("sch/Circuit/Circuit.ecfg", "SCH", schematic, {"title": "Circuit", "board": board}),
        ("sch/Circuit/Signals.esch2", "SCH_PAGE", page, {"title": "Signals", "schematic": schematic, "zIndex": 1}),
        ("pcb/Routing.epcb2", "PCB", pcb, {"title": "Routing", "board": board}),
    ]:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        head = {"docType": kind, "client": client, "uuid": doc_id, "updateTime": now,
                "version": str(now), "editVersion": "2.3.0", "user": {}}
        rows = [({"type": "DOCHEAD"}, head), ({"type": "META", "ticket": 1, "id": "META"}, meta)]
        path.write_text("".join(json.dumps(a) + "||" + json.dumps(b) + "|\n" for a, b in rows), encoding="utf-8")
    return file, page, pcb
