"""Prepare a NEW .epcb2 candidate from a reviewed native LINE-to-VIA teardrop.

Only rigid transforms of centered, same-size straight transitions. No clearance
solver, no editor writes. Run native validation, repour, DRC and netlist diff.
"""
import argparse
import json
import math
from pathlib import Path
import secrets


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def frame(line, via, layers):
    require(line["netName"] and line["netName"] == via["netName"], "different or unnamed net")
    require(line["layerId"] in layers, "not an enabled copper layer")
    require(via["viaType"] == "NORMAL" and
            line["layerId"] not in via.get("unusedInnerLayers", []), "unsupported via")
    for part in (line, via):
        require(not any(part.get(k) for k in ("locked", "groupId", "partitionId")),
                "locked, partitioned or grouped")
    size = line["width"], via["viaDiameter"], via["holeDiameter"]
    require(0 < size[0] < size[1] and 0 < size[2] < size[1], "bad dimensions")
    center = complex(via["centerX"], via["centerY"])
    ends = [complex(line[k + "X"], line[k + "Y"]) - center for k in ("start", "end")]
    require(ends.count(0j) == 1, "line must end exactly at via center")
    vec = sum(ends)
    require(math.isfinite(abs(vec)), "invalid coordinates")
    return center, vec / abs(vec), abs(vec), size


def generate(source, pcb, template, targets):
    """Preserve every source record, insert new records only in the requested PCB."""
    chunks = source.split("|\n")
    hdr = [json.loads(row.split("||", 1)[0]) for row in chunks if row.strip()]
    require(len(hdr) in (len(chunks), len(chunks) - 1), "unsupported empty records")
    heads = [i for i, h in enumerate(hdr) if h["type"] == "DOCHEAD"]
    require(heads and heads[0] == 0, "missing document header")

    def body(i):
        return json.loads(chunks[i].split("||", 1)[1].removesuffix("|"))

    found = [i for i in heads if body(i)["docType"] == "PCB" and body(i)["uuid"] == pcb]
    require(len(found) == 1, "expected one matching PCB")
    start = found[0]
    end = next((n for n in heads if n > start), len(hdr))
    ids = {h["id"] for h in hdr if "id" in h}
    index = {}
    layers = set()
    existing = set()
    for i in range(start + 1, end):
        h = hdr[i]
        if h["type"] not in ("LINE", "VIA", "TEARDROP", "LAYER"):
            continue
        b = body(i)
        require(b and h["id"] not in index, "deleted or duplicate record")
        index[h["id"]] = h["type"], b
        if h["type"] == "LAYER" and b["layerType"] in ("TOP", "BOTTOM", "SIGNAL"):
            if b.get("use") and not b.get("locked"):
                layers.add(b["layerId"])
        if h["type"] == "TEARDROP":
            existing.add(frozenset(b["refs"]))

    def get(key, kind):
        require(key in index and index[key][0] == kind, "missing " + kind)
        return index[key][1]

    sample = get(template, "TEARDROP")
    require(not any(sample.get(k) for k in ("locked", "groupId", "partitionId")),
            "unsupported template")
    lid, vid = sample["refs"]
    line = get(lid, "LINE")
    center, direction, length, size = frame(line, get(vid, "VIA"), layers)
    require(line["netName"] == sample["netName"] and line["layerId"] == sample["layerId"],
            "template net or layer mismatch")
    path = sample["path"]
    require(len(path) >= 11 and len(path) % 2 == 1 and path[2] == "L", "expected L polygon")
    xy = path[:2] + path[3:]
    require(all(type(v) in (int, float) and math.isfinite(v) for v in xy), "nonlinear path")
    points = [(complex(x, y) - center) / direction for x, y in zip(xy[::2], xy[1::2])]
    reach = max(z.real for z in points)
    radius = size[1] / 2
    require(points[0] == points[-1] and radius < reach < length and
            all(0 < z.real and abs(z.imag) <= radius for z in points) and
            min(map(abs, points)) <= radius + .001, "template outside transition")
    require(all(abs(z.real - reach) < .001 for z in points[:2]) and
            abs(points[0].imag + points[1].imag) < .001 and
            abs(abs(points[0] - points[1]) - size[0]) < .001, "bad neck")
    ticket = max(h.get("ticket", 0) for h in hdr[start:end])
    added = []
    for lid, vid in targets:
        key = frozenset((lid, vid))
        require(key not in existing, "duplicate teardrop")
        existing.add(key)
        line = get(lid, "LINE")
        origin, axis, span, dims = frame(line, get(vid, "VIA"), layers)
        require(dims == size and span > 2 * reach, "different size or short line")
        coords = [round(v, 4) for z in points for v in
                  ((origin + axis * z).real, (origin + axis * z).imag)]
        record = dict(partitionId="", netName=line["netName"], layerId=line["layerId"],
                      path=coords[:2] + ["L"] + coords[2:], groupId=0,
                      refs=[lid, vid], locked=False)
        uid = secrets.token_hex(8)
        require(uid not in ids, "id collision")
        ids.add(uid)
        ticket += 1
        h = dict(type="TEARDROP", ticket=ticket, id=uid)
        added.append("||".join(json.dumps(obj, ensure_ascii=False, allow_nan=False,
                                          separators=(",", ":")) for obj in (h, record)))
    require(added, "missing target")
    # Insert before an existing record so its final delimiter is preserved.
    chunks[end - 1:end - 1] = added
    return "|\n".join(chunks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pcb", required=True)
    parser.add_argument("--template", required=True)
    parser.add_argument("--target", nargs=2, action="append", required=True, metavar=("LINE", "VIA"))
    args = parser.parse_args()
    require(args.source.suffix == args.output.suffix == ".epcb2", "expected .epcb2")
    candidate = generate(args.source.read_text(encoding="utf-8-sig"), args.pcb,
                         args.template, args.target)
    with args.output.open("x", encoding="utf-8", newline="\n") as f:
        f.write(candidate)
    print(f"Prepared {len(args.target)} candidate(s). Validate on a closed project copy.")


if __name__ == "__main__":
    main()
