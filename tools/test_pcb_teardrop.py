import json
import unittest

from pcb_teardrop import generate


def fixture():
    data = []

    def add(kind, uid, **body):
        header = dict(type=kind, id=uid, ticket=len(data) + 1)
        data.append(json.dumps(header) + "||" + json.dumps(body))

    add("DOCHEAD", "head", uuid="board", docType="PCB")
    for i, layer in enumerate(["TOP", "BOTTOM"], 1):
        add("LAYER", f"layer{i}", layerId=i, layerType=layer, use=True)
    add("VIA", "a", centerX=0, centerY=0, netName="A", viaType="NORMAL",
        viaDiameter=10, holeDiameter=4)
    add("VIA", "b", centerX=20, centerY=30, netName="B", viaType="NORMAL",
        viaDiameter=10, holeDiameter=4)
    add("LINE", "x", startX=0, startY=0, endX=20, endY=0, width=2,
        layerId=1, netName="A")
    add("LINE", "y", startX=20, startY=60, endX=20, endY=30, width=2,
        layerId=2, netName="B")
    add("TEARDROP", "sample", layerId=1, netName="A", refs=["x", "a"],
        path=[7, 1, "L", 7, -1, 3, -4, 3, 4, 7, 1])
    add("DOCHEAD", "other", uuid="other", docType="FOOTPRINT")
    return "|\n".join(data)


class TeardropTest(unittest.TestCase):
    def test_rigid_transform_and_references(self):
        s = fixture()
        out = generate(s, "board", "sample", [("y", "b")])
        added = [line for line in out.splitlines() if line not in s.splitlines()]
        self.assertEqual(len(added), 1)
        header, record = map(json.loads, added[0].removesuffix("|").split("||"))
        self.assertEqual(header["type"], "TEARDROP")
        self.assertRegex(header["id"], r"^[a-f0-9]{16}$")
        self.assertEqual(record["path"], [19, 37, "L", 21, 37, 24, 33, 16, 33, 19, 37])
        self.assertEqual(record["refs"], ["y", "b"])
        self.assertEqual((record["netName"], record["layerId"]), ("B", 2))
        self.assertEqual(out.replace(added[0] + "\n", ""), s)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            generate(out, "board", "sample", [("y", "b")])

    def test_refuse_invalid_scope_and_repeated_target(self):
        with self.assertRaises(ValueError):
            generate(fixture(), "other", "sample", [("y", "b")])
        for bad in ([], [("y", "b")] * 2, [("y", "a")], [("x", "a")], [("b", "y")]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                generate(fixture(), "board", "sample", bad)

    def test_fail_closed(self):
        for key, value in [("width", 3), ("endX", 22), ("startY", 38),
                           ("locked", True), ("groupId", 3), ("layerId", 8),
                           ("netName", ""), ("partitionId", "part")]:
            with self.subTest(key=key):
                lines = fixture().split("|\n")
                h, b = lines[6].split("||")
                lines[6] = h + "||" + json.dumps({**json.loads(b), key: value})
                with self.assertRaises(ValueError):
                    generate("|\n".join(lines), "board", "sample", [("y", "b")])

    def test_refuse_non_numeric_path(self):
        with self.assertRaises(ValueError):
            generate(fixture().replace('"L"', '"ARC"'), "board", "sample", [("y", "b")])


if __name__ == "__main__":
    unittest.main()
