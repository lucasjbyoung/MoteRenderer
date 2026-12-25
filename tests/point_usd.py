"""One-level Hydra point instancing, with independent world transforms."""
import json
import struct


def test(work, stage, usd, command, render, compare):
    snap = json.loads(command("snapshot", stage, program=usd))
    assert len(snap["meshes"]) == len(snap["materials"]) == 2
    assert len(snap["instances"]) == 4
    expected = [
        [[.625, 0, 0], [0, .6, 0], [0, 0, .5], [-1, 0, -.25]],
        [[1, 0, 0], [0, 1.2, 0], [0, 0, .8], [.25, 0, -.25]],
        [[-.5, 0, 0], [0, 1.2, 0], [0, 0, -.4], [1, 0, -.25]],
    ]
    for index, matrix in enumerate(expected):
        item = snap["instances"][index]
        assert item["mesh"] == item["material"] == 0
        assert item["mask"] == (0 if index == 1 else 255)
        for row, reference in zip(item["transform"], matrix, strict=True):
            assert max(abs(a-b) for a, b in zip(row, reference, strict=True)) < 1e-6
        item["transform"] = matrix
    control = work / "swarm.mote"
    control.write_text(json.dumps(snap))
    frames = []
    for backend in ("cpu", "metal"):
        label = f"swarm-{backend}"
        raw = render(label, backend, 8, program=usd, scene=stage, aovs=True)
        assert raw == render(label+"-native", backend, 8, scene=control, aovs=True)
        frames.append(raw)
        geom = (work / label / "frame.geom").read_bytes()
        assert geom == (work / (label+"-native") / "frame.geom").read_bytes()
        assert {hit[4] for hit in struct.iter_unpack("<4f4I", geom)} == {0, 1, 3, 4}
    compare(*frames, "PointInstancer CPU/Metal", studio=False)
    changed = work / "changed-swarm.usda"
    source = stage.read_text()
    changed.write_text(source.replace("invisibleIds = [42]", "invisibleIds = [15, 55]"))
    other = json.loads(command("snapshot", changed, program=usd))
    assert [x["mask"] for x in other["instances"]] == [0, 255, 0, 255]
    assert render("swarm-changed", spp=8, program=usd, scene=changed, aovs=True) != frames[-1]
    for edit in ("float[] primvars:temperature = [1, 2, 3]", "float3[] scales = [(1,1,1)]"):
        changed.write_text(source.replace(next(line for line in source.splitlines() if " scales =" in line), "        "+edit))
        command("snapshot", changed, program=usd, fail=True)
    print("Hydra point transforms, mask, shared geometry and unsupported attributes PASS")

    beads = stage.with_name("beads.usda")
    sphere = json.loads(command("snapshot", beads, program=usd))
    assert sphere["meshes"][1] == {"primitive": "sphere"}
    assert len(sphere["instances"]) == 4
    for i, (x, y, r) in enumerate(((-1, .5, .5), (.25, 1.25, .25), (1, .375, .375)), start=1):
        assert sphere["instances"][i] == dict(mask=255, material=1, mesh=1,
                                             transform=[[r,0,0],[0,r,0],[0,0,r],[x,y,-.25]])
    control.write_text(json.dumps(sphere))
    frames = []
    for backend in ("cpu", "metal"):
        label = "beads-" + backend
        raw = render(label, backend, 8, program=usd, scene=beads, aovs=True)
        assert raw == render(label+"-native", backend, 8, scene=control, aovs=True)
        frames.append(raw)
        hits = struct.iter_unpack("<4f4I", (work / label / "frame.geom").read_bytes())
        assert {h[4] for h in hits} == {0, 1, 2, 3, 4}
    compare(*frames, "USD Points CPU/Metal", studio=False)
    source = beads.read_text()
    constant = source.replace("[1, 0.5, 0.75]", "[0.5]").replace('"vertex"', '"constant"')
    changed.write_text(constant)
    other = json.loads(command("snapshot", changed, program=usd))
    assert all(item["transform"][0][0] == .25 for item in other["instances"][1:])
    for bad in ("[0, 0.5, 1]", "[1, 1]"):
        changed.write_text(source.replace("[1, 0.5, 0.75]", bad))
        command("snapshot", changed, program=usd, fail=True)
    print("USD Points diameters, constant width and malformed widths PASS")

    reeds = stage.with_name("reeds.usda")
    native = reeds.with_suffix(".mote")
    expected = json.loads(native.read_bytes())
    snap = json.loads(command("snapshot",reeds,program=usd))
    assert snap["meshes"]==expected["meshes"]
    def check_transform(doc,scale):
        for row,ref in zip(doc["instances"][1]["transform"],expected["instances"][1]["transform"],strict=True):
            assert all(abs(a-scale*b)<1.e-6 for a,b in zip(row,ref,strict=True))
    check_transform(snap,1)
    control.write_text(json.dumps(snap))
    frames = []
    for backend in ("cpu","metal"):
        label = "reeds-"+backend
        raw = render(label,backend,8,program=usd,scene=reeds,aovs=True)
        assert raw==render(label+"-frozen",backend,8,scene=control,aovs=True)
        geom = (work/label/"frame.geom").read_bytes()
        assert geom==(work/(label+"-frozen")/"frame.geom").read_bytes()
        compare(render(label+"-ref",backend,8,scene=native,aovs=True),raw,"Independent Reeds "+backend,studio=False)
        ids = [h[4:] for h in struct.iter_unpack("<4f4I",geom)]
        assert {h[2] for h in ids if h[0]==2}==set(range(1,7))
        assert ids==[h[4:] for h in struct.iter_unpack("<4f4I",(work/(label+"-ref")/"frame.geom").read_bytes())]
        frames.append(raw)
    compare(*frames,"USD BasisCurves CPU/Metal",studio=False)
    source = reeds.read_text()
    changed = work/"reeds.usda"
    widths = "[0.375,0.25,0.0625, 0.5,0.375,0.25,0.125, 0.375,0.125]"
    changed.write_text(source.replace("metersPerUnit = 1","metersPerUnit = 0.01"))
    cm = json.loads(command("snapshot",changed,program=usd))
    check_transform(cm,.01)
    assert cm["meshes"][1]==expected["meshes"][1]
    for mode,values,expanded in (("constant","[0.5]",[.5]*9),("uniform","[0.5,0.25,1]",[.5]*3+[.25]*4+[1]*2),
                                 ("varying",widths,json.loads(widths))):
        changed.write_text(source.replace(widths,values).replace('"vertex"',f'"{mode}"'))
        group = json.loads(command("snapshot",changed,program=usd))["meshes"][1]["strands"]
        assert group["widths"]==expanded or mode=="constant" and group["widths"]==[.5]
    for before,after in [('"linear"','"cubic"'),('"nonperiodic"','"periodic"'),(widths,"[0.5]"),
                         (widths,widths.replace("0.0625","0")),("float[] widths","float[] unused"),
                         ("[3, 4, 2]","[3, 4, 1]"),("[71, 19, 45]","[71, 19, 71]"),
                         ("(0.5,0.5), ",""),("primvars:st","primvars:other"),
                         ("rel material:binding","normal3f[] normals = [(0,0,1)]\n            rel material:binding")]:
        assert before in source
        changed.write_text(source.replace(before,after))
        command("snapshot",changed,program=usd,fail=True)
    changed.write_text(source)
    print("USD linear nonperiodic BasisCurves, all four width modes, scale, IDs, UVs and invalid inputs PASS")
