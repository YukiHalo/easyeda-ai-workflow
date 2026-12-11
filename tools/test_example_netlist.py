"""Readback and file-safety regression checks for the live export example."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
from netlist import export_netlist


class ExportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.destination = Path(folder.name) / "netlist.json"
        self.session = Mock()

    def run_export(self, project="sample", pins=None):
        netlist = {"projectId": project, "components": [
            {"pinInfoMap": {} if pins is None else pins}
        ]}
        self.session.invoke.return_value = json.dumps(netlist)
        return export_netlist(self.session, "sample", "sheet", self.destination)

    def test_rejects_mismatched_project_and_empty_connectivity(self):
        for project in ("other", "sample"):
            with self.subTest(project=project), self.assertRaises(ValueError):
                self.run_export(project)
            self.assertFalse(self.destination.exists())

    def test_exports_connected_pins_and_protects_existing_evidence(self):
        pins = {"a": {"net": "NET_A"}, "b": {"net": "NET_A"}, "unused": {"net": ""}}
        stats = self.run_export(pins=pins)
        self.assertEqual((stats["nets"], stats["connected_pins"]), (1, 2))
        previous = self.destination.read_bytes()
        with self.assertRaises(FileExistsError):
            self.run_export(pins={"a": {"net": "NET_B"}})
        self.assertEqual(previous, self.destination.read_bytes())
