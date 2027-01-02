"""Run the native Mac window, then compare the published film to the CLI and MCP."""
import json
import os
from pathlib import Path
import resource
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from mcp_client import Client

root = Path(__file__).resolve().parents[1]
bundle = root / "build/Mote.app"
cli = root / "build/mote-render"
studio = root / "fixtures/studio.mote"


def print_scene(work):
    target = work / "Print.mote"
    if "--print-file" in sys.argv:
        shutil.copyfile(sys.argv[sys.argv.index("--print-file") + 1], target)
    else:
        assets = work / "print-maps"
        assets.mkdir()
        stage = runpy.run_path(str(root/"fixtures/print_tile.py"))["generate"](assets)
        reader = bundle/"Contents/MacOS/mote-render-usd"
        target.write_bytes(subprocess.check_output([reader, "snapshot", stage], timeout=30))
        shutil.rmtree(assets)
    return target


def finder_print(work):
    # Let Launch Services send a document event to this exact bundle. Never set the default.
    target = print_scene(work)
    original = target.read_bytes()
    output, error = work/"stdout", work/"stderr"
    subprocess.run(["/usr/bin/open", "-n", "-W", "-a", bundle, "--stdout", output, "--stderr", error,
                    "--env", "MOTE_APP_CHECKS=" + str(work), target, "--args", "--app-test", "--finder-print"],
                   check=True, timeout=75)
    log = output.read_text()
    print(log, end="")
    assert "Print open, File menu, explicit export consent and moved PNGs PASS" in log, error.read_text()[-1000:]
    assert "Mote app PASS" in log and target.read_bytes() == original


def window(work):
    subprocess.run(["codesign", "--verify", "--strict", bundle], check=True)
    for fixture in ("fold", "knot", "interchange"):
        subprocess.run([sys.executable, root/f"fixtures/{fixture}.py", work], check=True)
    # Test the import sheet with an authored glTF atlas transform.
    cards = work/"Cards.gltf"
    scene = json.loads(cards.read_bytes())
    scene["extensionsUsed"] = ["KHR_texture_transform"]
    texture = scene["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]
    texture["extensions"] = {"KHR_texture_transform":dict(scale=[-.75,.8],offset=[.8,.15],rotation=.15)}
    cards.write_text(json.dumps(scene))
    for name in ("studio.usda","reeds.usda","reeds.mote"):
        shutil.copyfile(root/"fixtures"/name,work/name)
    # The same app check opens the authored playhead and steps to 2.5.
    # For a long shot use the optional 480x288 Meridian Motion bake.
    deformation = root / "fixtures/pennant.mote"
    if "--meridian" in sys.argv:
        deformation = Path(sys.argv[sys.argv.index("--meridian")+1]).resolve(strict=True)
    drop = work / "Drop scenes" / deformation.name
    drop.parent.mkdir()
    shutil.copyfile(deformation, drop)
    if "openpbr=1" in subprocess.check_output([cli, "info"], text=True):
        glaze = json.loads(subprocess.check_output([sys.executable, root/"fixtures/glaze.py"]))
        glaze.update(width=160, height=100)
        (work/"glaze.mote").write_text(json.dumps(glaze))
    env = dict(os.environ, MOTE_APP_CHECKS=str(work))
    capture = env.get("MOTE_CAPTURE")
    start = time.monotonic()
    log = []
    args = [bundle / "Contents/MacOS/Mote", "--app-test"]
    mesh_check = next((flag for flag in ("--alembic","--polygon","--wavefront","--package","--flag","--vdb") if flag in sys.argv),None)
    if "--inspect" in sys.argv:
        source = Path(sys.argv[sys.argv.index("--inspect")+1]).resolve(strict=True)
        shutil.copyfile(source, work/"Mosaic Study.mote")
        runpy.run_path(str(root/"fixtures/spiral.py"))["generate"](work)
        (work/"alias.mote").symlink_to(studio)
        (work/"directory.mote").mkdir()
        (work/"wrong.txt").write_text("other")
        (work/"broken.mote").write_text("broken")
        (work/"Mosaic.usdz").touch()
        with (work/"large.mote").open("wb") as stream:
            stream.truncate(8*1024*1024+1)
        args.extend(["--inspect",studio])
    elif mesh_check:
        model = Path(sys.argv[sys.argv.index(mesh_check)+1]).resolve(strict=True)
        if mesh_check=="--package":
            model = Path(shutil.copyfile(model,work/"Mosaic.usdz"))
        args.extend([mesh_check,model])
    elif "--gltf-export" in sys.argv:
        args.extend(["--gltf-export",print_scene(work)])
    elif "--usd-export" in sys.argv:
        print_scene(work)
        args.extend(["--usd-export",studio])
    elif "--exchange" in sys.argv:
        args.extend(["--exchange",Path(sys.argv[sys.argv.index("--exchange")+1]).resolve(strict=True)])
    elif "--field" in sys.argv:
        subprocess.run([sys.executable,root/"fixtures/interchange.py",work,"--field"],check=True)
        args.extend(["--field",work/"Field.glb"])
    elif "--workspace" in sys.argv:
        args.append("--workspace")
    elif "--gallery" in sys.argv:
        args.append("--gallery")
        if "--launch-model" in sys.argv:
            args.append(work / "Galleria.glb")
    elif "--waves" in sys.argv:
        args.append("--waves")
    elif "--vessel" in sys.argv:
        args.append("--vessel")
    elif "--nested" in sys.argv:
        args.append("--nested")
    elif "--facets" in sys.argv:
        args.append("--facets")
    elif "--fire" in sys.argv:
        args.append("--fire")
    elif "--region" in sys.argv:
        args.append("--region")
    elif "--launch-model" in sys.argv:
        args.append(work / "Galleria.glb")
    if "--foreground" in sys.argv:
        # Launch Services can give the isolated app a key window when a
        # direct child of a background process cannot activate its Edit menu.
        if capture:
            raise ValueError("Use the direct test process for timed captures")
        output, error = work/"stdout", work/"stderr"
        subprocess.run(["/usr/bin/open","-n","-W","-a",bundle,"--stdout",output,"--stderr",error,
                        "--env","MOTE_APP_CHECKS="+str(work),"--args",*args[1:]],check=True,timeout=210)
        log = output.read_text().splitlines(keepends=True)
        assert "Mote app PASS" in "".join(log), ("".join(log[-12:]), error.read_text()[-500:])
        print("".join(log),end="")
    else:
        with subprocess.Popen(args, env=env, cwd=work,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as proc:
            # The illustrated run includes the static grid pair, uniform
            # overlaps, capture holds and cold shader builds.
            guide = env.get("MOTE_GUIDE_GALLERY") == "1" and "--gallery" in sys.argv
            timer = threading.Timer(480 if guide else 210 if capture == "1" else 150, proc.kill)
            timer.start()
            try:
                for line in proc.stdout:
                    log.append(line)
                    if line.startswith("WINDOW "):
                        number = int(line.split()[1])
                        print(f"Process to window {1000*(time.monotonic()-start):.2f} ms")
                    if line.startswith("CHECK ") and capture in ("1", line.split()[1]):
                        out = root / "build/app-captures"
                        out.mkdir(exist_ok=True)
                        path = out / (line.split()[1] + ".png")
                        target = int(line.split()[2]) if line.split()[1] in ("Timings","SavePreset","Presets","Inspect","LakeSavePreset","LakePresets","Voice","Jobs","Organise","Support") else number
                        # AppKit can assign a sheet its window number before WindowServer
                        # exposes an image. Stay inside mark()'s 950 ms hold.
                        for attempt in range(4):
                            grab = subprocess.run(["screencapture", "-x", "-o", "-l", str(target), path],
                                                  capture_output=True)
                            if grab.returncode == 0:
                                break
                            if attempt == 3:
                                grab.check_returncode()
                            time.sleep(.1)
                    if line.startswith(("Movie direct ", "Direct sequence ", "Scrub ", "Slider ", "Full shot ", "Alembic ", "Mac scene drop", "External ", "USD ", "Repeat ", "Import time ", "Surface ", "Field ", "Preset ", "RENDER ", "TIMINGS ", "Free view", "Settled Metal", "3DS ", "MODEL ", "First drawable", "Cancelled after", "Edit through", "Mote app")):
                        print(line.rstrip())
                assert proc.wait(timeout=5) == 0, "".join(log[-20:])
            finally:
                timer.cancel()
                if proc.poll() is None:
                    proc.kill()
    text = "".join(log)
    if "--waves" in sys.argv:
        assert "Wave edit, geometry, history, saved clip and scrub replay PASS" in text and "Mote app PASS" in text
        opts=dict(backend="metal",spp=128,seed=42,aovs="geometry",hit_order="stable")
        direct(work,"LakeWaves",work/"LakeWaves.mote",**opts)
        replay(work,[("LakeWaves",bundle/"Contents/Resources/Examples/Breeze.mote",opts)])
        return
    if "--vessel" in sys.argv:
        assert "Vessel fill, geometry, undo, redo and saved scene replay PASS" in text and "Mote app PASS" in text
        opts=dict(backend="metal",spp=256,seed=42,aovs="geometry",hit_order="stable")
        direct(work,"Waterline",work/"Waterline.mote",**opts)
        replay(work,[("Waterline",bundle/"Contents/Resources/Examples/Sounding.mote",opts)])
        helper=bundle/"Contents/MacOS/mote-render-usd"
        if helper.is_file():
            dest=work/"bundled-waterline"
            subprocess.run([helper,"render",work/"Waterline.mote","--backend","metal","--spp","256","--seed","42",
                            "--format","raw","--hit-order","stable","--output",dest],check=True,stdout=subprocess.DEVNULL)
            assert (dest/"frame.rgba").read_bytes()==(work/"Waterline.rgba").read_bytes()
            print("Bundled USD worker resolves shaders and matches vessel PASS")
        return
    if "--nested" in sys.argv:
        assert "Rough liquid containment, history and matched index PASS" in text and "Mote app PASS" in text
        glass=dict(backend="metal",spp=256,seed=42,aovs="geometry",hit_order="stable")
        direct(work,"FrostedLagoon",work/"FrostedLagoon.mote",**glass)
        replay(work,[("FrostedLagoon",bundle/"Contents/Resources/Examples/Stillwater.mote",glass)])
        return
    if "--facets" in sys.argv or ("--gallery" in sys.argv and env.get("MOTE_GUIDE_GALLERY")=="1"):
        assert "Mote app PASS" in text
        assert "Lake scattering, unchanged geometry and history PASS" in text
        glass = dict(backend="metal",spp=256,seed=42,aovs="geometry",hit_order="stable")
        direct(work,"LakeGlass",work/"LakeGlass.mote",**glass)
        replay(work,[("LakeGlass",bundle/"Contents/Resources/Examples/Alpenglow.mote",glass)])
        if "--facets" in sys.argv:
            return
    if "--fire" in sys.argv:
        assert "Fire colour, stop insertion, undo, redo, removal, blackbody and reopen PASS" in text
        assert "Mote app PASS" in text
        scene=bundle/"Contents/Resources/Examples/Ember.mote"
        opts=dict(backend="metal",spp=256,seed=42,aovs="geometry")
        direct(work,"ember",scene,**opts)
        direct(work,"lagoon",work/"lagoon.mote",**opts)
        replay(work,[(name,scene,opts) for name in ("ember","lagoon")])
        assert "Aurora light-only field, density switch and undo PASS" in text
        sky=bundle/"Contents/Resources/Examples/Aurora.mote"
        opts=dict(backend="metal",spp=64,seed=42,aovs="geometry",hit_order="stable")
        direct(work,"aurora",sky,**opts)
        replay(work,[(name,sky,opts) for name in ("aurora","night")])
        return
    if "--workspace" in sys.argv:
        assert "Mote app PASS" in text and "Workspace checks PASS" in text
        print(next(line for line in log if line.startswith("Workspace checks PASS")).strip())
        sys.exit(0)
    if "--gallery" in sys.argv:
        assert "Mote app PASS" in text and "First drawable" in text
        if "--launch-model" in sys.argv:
            assert "Cancelled initial model preview" in text
        assert "Keyboard favourite and unchanged workspace PASS" in text
        assert "Workflow action, paired jobs, keyboard and untouched workspace PASS" in text
        assert "13 total, both review pages PASS" in text
        assert "Partial contact sheet, preserved diagnosis and retry PASS" in text
        assert "Movie direct 4444" in text and "playhead and cancel PASS" in text
        assert "Direct image sequence, 13 exact images, playhead, cancellation and collision PASS" in text
        assert "Sequence preview, renumber, collision and linear export PASS" in text
        if env.get("MOTE_GUIDE_GALLERY") == "1":
            assert "Convex fog, mirror, unchanged geometry and undo PASS" in text
            assert "Fog regions, swapped exact film, geometry, removal and undo PASS" in text
            assert "Overlapping fog, priority swap, removal and undo PASS" in text
            assert "Static grid, uniform bank, swap, storage and undo PASS" in text
            assert "Two static grids, swap and undo PASS" in text
            assert "Same-profile density key swap PASS" in text
            assert "Independent fog tracks, swap, protection and undo PASS" in text
            assert "Layered wind, swap, protected keys and undo PASS" in text
            assert "Gallery guide controls PASS" in text
            assert "Density animation, fractional key, hold, clear and undo PASS" in text
            assert "Velocity alignment, drift, reverse, removal and undo PASS" in text
            assert "Thermal emission, velocity, zero strength and undo PASS" in text
        cases = []
        for name in ("Sunbreak","Alpenglow","Drift"):
            path = bundle/"Contents/Resources/Examples"/(name+".mote")
            settings = dict(backend="metal",spp=64,seed=42,aovs="geometry",hit_order="stable")
            direct(work,name,path,**settings)
            cases.append((name,path,settings))
        replay(work,cases)
        print("Peak child RSS %.1f MiB" % (resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 2**20))
        return
    if "--inspect" in sys.argv:
        assert "Inspection stopped, replayed, closed and opened PASS" in text
        assert (work/"Mosaic Study.mote").read_bytes() == source.read_bytes()
        for ext, origin in [("mote",work/"Mosaic Study.mote"),("ply",work/"Spiral.ply"),("stl",work/"Spiral.stl")]:
            name = "inspect-"+ext
            original = work/("agent-"+ext+"."+ext)
            shutil.copyfile(origin,original)
            options = dict(width=400 if ext=="mote" else 480,height=300,backend="metal",spp=8,seed=42,aovs="none")
            direct(work,name,original,**options)
            replay(work,[(name,original,options)])
        return
    if mesh_check=="--package":
        assert "Native USDZ import and render PASS" in text
        expected = json.loads(subprocess.check_output([bundle/"Contents/MacOS/mote-render-usd","snapshot",args[-1]]))
        args[-1].unlink()
        scene = json.loads((work/"mosaic.mote").read_bytes())
        assert len(scene["textures"])==3 and scene["textures"]==expected["textures"]
        assert scene["meshes"]==expected["meshes"] and scene["camera"]==expected["camera"]
        direct(work,"mosaic",work/"mosaic.mote",backend="metal",spp=32,seed=42,aovs="geometry")
        return
    if mesh_check=="--vdb":
        if model.name in ("Corona.vdb","HaloClear.vdb"):
            assert "Independent OpenVDB preview and render PASS" in text
            flags=["--temperature-grid","temperature","--flame-grid","flame","--weighting","independent",
                   "--view","front","--strength","4"]
            path=work/"independent.mote"
            path.write_bytes(subprocess.check_output([cli,"import-vdb",model,*flags]))
            assert json.loads((work/"light.mote").read_bytes())["medium"]==json.loads(path.read_bytes())["medium"]
            direct(work,"light-preview",path,backend="metal",width=480,height=300,spp=128,seed=42)
            direct(work,"light",path,backend="metal",spp=32,seed=42,aovs="geometry")
            print(model.stem,next(line for line in text.splitlines() if line.startswith("Independent import")),"PASS")
            return
        if model.name in ("Cinder-01.vdb","Beacon-01.vdb"):
            stem=model.stem.split("-")[0]
            if stem=="Beacon": assert "Beacon flame and staggered velocity PASS" in text
            assert "VDB heat, wind, bank and swap PASS" in text
            assert "OpenVDB channels, sequence, subframe replay and removal PASS" in text
            for line in log:
                if line.startswith(stem+" accept to first drawable "):
                    print(line.rstrip())
            print(stem+" OpenVDB PASS")
            return
        assert "OpenVDB preview, Exact refusal, scale, reset and render PASS" in text
        print("Nimbus OpenVDB PASS")
        return
    if mesh_check=="--flag":
        assert "Flag height 2 → 2.25 → 2 m PASS" in text
        print("Flag height 2 → 2.25 → 2 m PASS")
        return
    if mesh_check in ("--polygon","--wavefront"):
        wavefront=mesh_check=="--wavefront"
        assert ("Native Wavefront preview and render PASS" if wavefront else
                "Native mesh dimensions, scale, smooth and render PASS") in text
        flags=[] if wavefront else ["--normals","smooth"]
        expected=json.loads(subprocess.check_output([cli,"import-"+args[-1].suffix[1:].lower(),args[-1],*flags]))
        assert json.loads((work/"mesh.mote").read_bytes())["meshes"]==expected["meshes"]
        direct(work,"mesh",work/"mesh.mote",backend="metal",spp=32,seed=42,aovs="geometry")
        return
    if mesh_check=="--alembic":
        assert "Alembic sampled preview and render PASS" in text
        expected = json.loads(subprocess.check_output([cli,"import-abc",args[-1],"--seconds",".5"]))
        assert json.loads((work/"sail.mote").read_bytes())["meshes"] == expected["meshes"]
        direct(work,"sail",work/"sail.mote",backend="metal",spp=32,seed=42,aovs="geometry")
        assert "Alembic full shot and scrub PASS" in text
        expected=json.loads(subprocess.check_output([cli,"import-abc",args[-1],"--mode","animation","--seconds",".5"]))
        actual=json.loads((work/"sail-motion.mote").read_bytes())
        assert actual["animation"] == expected["animation"] and actual["instances"] == expected["instances"]
        direct(work,"sail-motion",work/"sail-motion.mote",backend="metal",spp=32,seed=42,aovs="geometry")
        return
    if "--gltf-export" in sys.argv:
        assert "Print glTF, GLB, OBJ, PLY, STL, consent reset, timing and unchanged original PASS" in text
        for ext in ("glb","gltf","obj","ply","stl"):
            target = work / ("CLI " + ext)
            plan = json.loads(subprocess.check_output([cli,"export-scene",work/"Print.mote","--format",ext,
                                                       "--allow-lossy","--output",target]))
            moved = (work/("Copy "+ext)).rename(work/("Moved "+ext))
            assert sorted(p.name for p in moved.iterdir()) == sorted(plan["files"])
            for name in plan["files"]:
                assert (moved/name).read_bytes() == (target/name).read_bytes(), name
        print("App files match CLI for GLB, glTF, OBJ, PLY and STL PASS")
        return
    if "--usd-export" in sys.argv:
        assert "Print open, File menu, explicit export consent and moved PNGs PASS" in text
        assert "USD export strict preflight, edited frame and reopen PASS" in text
        assert "USD current subframe, full shot, approval reset and unchanged playhead PASS" in text
        assert "USDZ single file, approval reset and relocated maps PASS" in text
        animated = work/"Motion copy/Scene.usdc"
        assert animated.read_bytes().startswith(b"PXR-USDC")
        expected = work/"Motion CLI"
        subprocess.run([bundle/"Contents/MacOS/mote-render-usd","export-scene",
                        bundle/"Contents/Resources/Examples/Motion.mote","--animated","--format","usdc",
                        "--output",expected],check=True,stdout=subprocess.DEVNULL)
        assert animated.read_bytes() == (expected/"Scene.usdc").read_bytes()
        return
    if "--exchange" not in sys.argv and "--field" not in sys.argv:
        assert "Region drag, resize, undo, raw replay, detail, live and cancellation PASS" in text
        scene = bundle/"Contents/Resources/Examples/Solstice.mote"
        region = dict(backend="metal",spp=512,seed=42,aovs="geometry",region=[184,64,160,160],region_scale=2)
        direct(work,"region",scene,**region)
        replay(work,[("region",scene,region)])
        if "--region" in sys.argv:
            assert "Mote app PASS" in text
            return
    if "--exchange" not in sys.argv and "--field" not in sys.argv:
        assert "Save Render Preset shortcut and disk replay PASS" in text
        if (bundle / "Contents/Resources/Mote-User-Guide.pdf").exists():
            assert "Bundled guide PASS" in text
        out = work/"shutter-direct"
        subprocess.run([cli,"render",root/"fixtures/motion.mote","--time","25","--spp","128",
                        "--shutter",'{"open":-0.25,"close":0.25,"slices":4,"pattern":"midpoint"}',
                        "--filter","tent","--filter-radius","900","--seed-mode","per_frame",
                        "--aovs","motion","--format","raw","--output",out],check=True,stdout=subprocess.DEVNULL)
        assert (out/"frame.rgba").read_bytes()==(work/"shutter.rgba").read_bytes()
        assert (out/"frame.motion").read_bytes()==(work/"shutter-set/frame.motion").read_bytes()
        print("Mac shutter, motion vectors and pixel filter match CLI PASS")
        assert "Mac scene drop after Particles PASS" in text
        out = work/"drop-direct"
        subprocess.run([cli,"render",drop,"--spp","32","--aovs","geometry",
                        "--format","raw","--output",out],check=True,stdout=subprocess.DEVNULL)
        for fmt in ("rgba","geom"):
            assert (out/f"frame.{fmt}").read_bytes()==(work/f"drop.{fmt}").read_bytes(), fmt
        print("Mac dropped scene matches CLI", deformation.name, "PASS")
        out = work/"pennant-direct"
        subprocess.run([cli,"render",drop,"--time","2.5","--spp","32",
                        "--aovs","motion","--format","raw","--output",out],check=True,stdout=subprocess.DEVNULL)
        for fmt in ("rgba","geom","motion"):
            assert (out/f"frame.{fmt}").read_bytes()==(work/"pennant-set"/f"frame.{fmt}").read_bytes(), fmt
        print("Mac fractional frame matches CLI", deformation.name, "PASS")
        plume = bundle/"Contents/Resources/Examples/Plume.mote"
        direct(work,"plume",plume,backend="metal",spp=32,seed=42,aovs="geometry")
        assert (work/"plume.geom").read_bytes()==(work/"plume-cli/frame.geom").read_bytes()
        thicker = json.loads(plume.read_bytes())
        thicker["meshes"][1]["strands"]["width_scale"]=1.65
        assert json.loads((work/"thicker.mote").read_bytes())==thicker
        direct(work,"thicker",work/"thicker.mote",backend="metal",spp=32,seed=42,aovs="geometry")
        settings = dict(backend="metal",spp=32,seed=42,aovs="geometry")
        tresses = plume.with_name("Tresses.mote")
        direct(work,"tresses",tresses,**settings)
        tidepool = plume.with_name("Tidepool.mote")
        glass = dict(settings,spp=256)
        direct(work,"tidepool",tidepool,**glass)
        direct(work,"matched",work/"matched.mote",**glass)
        stillwater = plume.with_name("Stillwater.mote")
        direct(work,"stillwater",stillwater,**glass)
        replay(work,[("tidepool",tidepool,glass),("matched",tidepool,glass),("stillwater",stillwater,glass)])
        solstice = plume.with_name("Solstice.mote")
        direct(work,"solstice",solstice,**glass)
        global_scene = work/"global-fog.mote"
        local_fog = json.loads(solstice.read_bytes())["medium"]
        assert json.loads(global_scene.read_bytes())["medium"] == {
            k:v for k,v in local_fog.items() if k in ("extinction","albedo","g")}
        direct(work,"global-fog",global_scene,**glass)
        direct(work,"clear",work/"clear.mote",**glass)
        direct(work,"colour-fog",work/"colour-fog.mote",**glass)
        direct(work,"billows",work/"billows.mote",**glass)
        direct(work,"wisps",work/"wisps.mote",**glass)
        direct(work,"rotated",work/"rotated.mote",**glass)
        replay(work,[(name,solstice,glass) for name in ("solstice","clear","colour-fog","billows","wisps","rotated","global-fog")])
        atmosphere = plume.with_name("Atmosphere.mote")
        perfume = dict(settings,spp=1024)
        direct(work,"atmosphere",atmosphere,**perfume)
        replay(work,[("atmosphere",atmosphere,perfume)])
        direct(work,"dyed",work/"dyed.mote",**settings)
        replay(work,[("plume",plume,settings),("thicker",plume,settings),
                     ("tresses",tresses,settings),("dyed",work/"reeds.mote",settings)])
    if "--exchange" in sys.argv:
        checks = ("CHECK ExternalRender","RENDER External fast","RENDER External stable",
                  "Mote Metal stable hit order","Mote Metal samples=")
    elif "--field" in sys.argv:
        checks = ("Field frame", "CHECK Field", "Mote Metal samples=[0,2)", "Mote Metal reused viewport scene")
        assert text.count("Mote Metal reused viewport scene") >= 10
    else:
        if "--launch-model" in sys.argv:
            assert "Cancelled initial model preview" in text
        checks = ("Mote Metal samples=[0,13)", "Mote Metal geometry pixels=307200", "CHECK Light", "CHECK Compare",
                  "CHECK Timings", "CHECK SavePreset", "CHECK Presets", "RENDER Motion 25", "Reeds unedited orbit, native undo, redo and exact view history PASS",
                  "Reeds Free view undo, redo, orbit, reset and exact replay PASS", "Mac sequence pause, resume, scrub and geometry PASS",
                  "RENDER Visibility", "Metal reused mesh acceleration structures and rebuilt instances")
    for token in ("Metal RT device=", "Mote app PASS", *checks):
        assert token in text, token
    print("Peak child RSS %.1f MiB" % (resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 2**20))


def direct(work, name, scene, **settings):
    dest = work / (name + "-cli")
    opts = [part for key, val in settings.items()
            for part in ("--"+key.replace("_", "-"), *map(str,val if isinstance(val,list) else [val]))]
    program = root / "build/mote-render-usd" if scene.suffix == ".usda" else cli
    if scene.suffix == ".usda" and not program.is_file():
        # The portable reader only snapshots. Render its output independently.
        frozen = work / (name + "-cli.mote")
        with frozen.open("xb") as out:
            subprocess.run([bundle/"Contents/MacOS/mote-render-usd", "snapshot", scene],
                           stdout=out, check=True, timeout=30)
        scene, program = frozen, cli
    subprocess.run([program, "render", scene, "--format", "all", "--output", dest, *opts],
                   stdout=subprocess.DEVNULL, timeout=30, check=True)
    exts = ["rgba","geom"] if name in ("external","Sunbreak","Alpenglow","Drift","aurora","LakeWaves") else ["rgba"]
    if name == "baseline":
        exts += ["png", "geom"]
        if (dest / "frame.exr").exists():
            exts.append("exr")
    for ext in exts:
        actual = (work / (name+"."+ext)).read_bytes()
        reference = (dest / ("frame."+ext)).read_bytes()
        if actual != reference and len(actual) == len(reference) and ext in ("rgba","geom"):
            stride = 16 if ext == "rgba" else 32
            changed = [i//stride for i in range(0,len(actual),stride)
                       if actual[i:i+stride] != reference[i:i+stride]]
            raise AssertionError((name,ext,len(changed),"changed pixels, first indices",changed[:8]))
        assert actual == reference and len(reference), (name, ext, len(actual), len(reference))
    info = json.loads((dest/"result.json").read_text())
    print(f'{name} CLI {info["render_ms"]:.2f} ms, app equals CLI {", ".join(exts)} PASS')


def replay(work, cases):
    scenes = dict.fromkeys(source for _,source,_ in cases)
    inputs = [arg for file in scenes for arg in ("--scene",file)]
    with subprocess.Popen([sys.executable, root / "tools/mote_mcp.py", *inputs], cwd=work, text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            client = Client(proc)
            client.send("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                           clientInfo=dict(name="mac-app", version="1")))
            client.send("notifications/initialized", notify=True)
            for name, scene, settings in cases:
                revision = 0
                if name in ("billows","wisps","rotated"):
                    field=dict(profile="billows" if name=="billows" else "wisps",scale=1.5)
                    if name!="billows":
                        field["storage"]="sparse"
                    edits = [dict(op="add",path="/medium/density",value=field)]
                    if name=="rotated":
                        edits.append(dict(op="add",path="/medium/rotation",value=[12,-25,18]))
                    revision = client.call("edit",scene=scene.stem,changes=edits)["revision"]
                    assert json.loads(client.snapshot(scene.stem,revision)) == json.loads((work/(name+".mote")).read_bytes())
                if name == "night":
                    edits=[dict(op="remove",path="/medium/temperature/weighting")]
                    revision=client.call("edit",scene=scene.stem,changes=edits)["revision"]
                if name == "lagoon":
                    props=client.call("describe",section="snapshot")["snapshot"]["properties"]
                    heat=props["medium"]["properties"]["temperature"]["properties"]
                    ramp=heat["colour_ramp"]["x-mote-presets"]["Lagoon"]
                    changes=[dict(op="add",path="/medium/temperature/colour_ramp",value=ramp)]
                    revision=client.call("edit",scene=scene.stem,changes=changes)["revision"]
                    assert json.loads(client.snapshot(scene.stem,revision)) == json.loads((work/"lagoon.mote").read_bytes())
                if name == "global-fog":
                    edits = [dict(op="remove",path="/medium/"+k) for k in ("center","size")]
                    revision = client.call("edit",scene=scene.stem,revision=0,changes=edits)["revision"]
                    assert json.loads(client.snapshot(scene.stem,revision)) == json.loads((work/"global-fog.mote").read_bytes())
                if name == "colour-fog":
                    from fog import COLOUR
                    edits = [dict(op="add",path="/medium/"+k,value=v) for k,v in COLOUR.items()]
                    revision = client.call("edit",scene=scene.stem,changes=edits)["revision"]
                    assert json.loads(client.snapshot(scene.stem,revision)) == json.loads((work/"colour-fog.mote").read_bytes())
                if name == "clear":
                    edits = [dict(op="replace",path="/medium/extinction",value=0)]
                    revision = client.call("edit",scene=scene.stem,changes=edits)["revision"]
                    assert json.loads(client.snapshot(scene.stem,revision)) == json.loads((work/"clear.mote").read_bytes())
                if name=="LakeWaves":
                    edits=[dict(op="replace",path="/animation/"+key,value=v)
                           for key,v in (("frame",47),("waves/scale",1.5),("waves/reverse",True))]
                    revision=client.call("edit",scene=scene.stem,changes=edits)["revision"]
                    assert json.loads(client.snapshot(scene.stem,revision))==json.loads((work/"LakeWaves.mote").read_bytes())
                if name=="Waterline":
                    edits=[dict(op="replace",path="/meshes/0/vessel/fill",value=.44)]
                    revision=client.call("edit",scene=scene.stem,changes=edits)["revision"]
                    assert json.loads(client.snapshot(scene.stem,revision))==json.loads((work/"Waterline.mote").read_bytes())
                if name in ("LakeGlass","FrostedLagoon"):
                    index,mode=(0,"multiple") if name=="LakeGlass" else (1,"nested")
                    edits = [dict(op="add",path=f"/materials/{index}/"+key,value=value)
                             for key,value in (("alpha",.2),("glass_scattering",mode))]
                    revision = client.call("edit",scene=scene.stem,changes=edits)["revision"]
                    assert json.loads(client.snapshot(scene.stem,revision)) == json.loads((work/(name+".mote")).read_bytes())
                if name == "matched":
                    edits = [dict(op="replace",path="/materials/1/ior",value=1.52)]
                    revision = client.call("edit",scene=scene.stem,changes=edits)["revision"]
                    assert json.loads(client.snapshot(scene.stem,revision)) == json.loads((work/"matched.mote").read_bytes())
                if name == "dyed":
                    surfaces = json.loads(scene.read_bytes())["materials"]
                    surfaces.append(dict(kind="hair",color=[1]*3))
                    edits = [dict(op="replace",path="/materials",value=surfaces),
                             dict(op="replace",path="/instances/1/material",value=len(surfaces)-1)]
                    revision = client.call("edit",scene=scene.stem,changes=edits)["revision"]
                    assert json.loads(client.snapshot(scene.stem,revision)) == json.loads((work/"dyed.mote").read_bytes())
                if name == "thicker":
                    edits = [dict(op="add",path="/meshes/1/strands/width_scale",value=1.65)]
                    revision = client.call("edit",scene=scene.stem,changes=edits)["revision"]
                    assert json.loads(client.snapshot(scene.stem,revision)) == json.loads((work/"thicker.mote").read_bytes())
                if name.endswith("-surface"):
                    # Make the same edits on the frozen source via MCP paths.
                    linked = scene.stem == "Cards"
                    index = 0 if linked else 3
                    prefix = f"/materials/{index}/"
                    edits = []
                    for key, value in [("base_color",[.06,.34,.78]),("base_metalness",.25),("specular_roughness",.58)]:
                        node = "tint" if key=="base_color" else key
                        path = f"nodes/{node}/inputs/in2" if linked else "inputs/"+key
                        edits.append(dict(op="replace",path=prefix+path,value=value))
                    for key,value in [("geometry_tangent",[1,0,0]),("coat_weight",.65),("geometry_thin_walled",True)]:
                        edits.append(dict(op="add",path=prefix+"inputs/"+key,value=value))
                    revision = client.call("edit",scene=scene.stem,changes=edits)["revision"]
                    assert json.loads(client.snapshot(scene.stem,revision)) == json.loads((work/(name+".mote")).read_bytes())
                job = client.call("render", scene=scene.stem, revision=revision, format="raw", **settings)["job"]
                result = client.wait(job,timeout=45 if name in ("LakeGlass","FrostedLagoon","Waterline","LakeWaves") else 10)
                assert result["state"] == "complete", result
                for ext in (["rgba", "geom"] if name in ("baseline","plume","Sunbreak","Alpenglow","Drift","aurora","LakeWaves") else ["rgba"]):
                    assert client.read(job, ext) == (work/(name+"."+ext)).read_bytes(), (name, ext)
                print(name, "app equals MCP PASS")
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10) == 0


def run():
    with tempfile.TemporaryDirectory(prefix="mote-app-", dir=root/"build") as tmp:
        work = Path(tmp)
        if "--finder-print" in sys.argv:
            finder_print(work)
            return
        window(work)
        if any(opt in sys.argv for opt in ("--gallery","--region","--fire","--facets","--nested","--vessel","--waves","--gltf-export","--usd-export","--alembic","--polygon","--wavefront","--package","--flag","--vdb","--inspect")):
            return
        if "--exchange" in sys.argv:
            direct(work,"external",work/"external.mote",backend="metal",spp=32,seed=42,aovs="geometry",
                   hit_order="stable")
            return
        if "--field" in sys.argv:
            source = work/"Field.glb"
            settings = dict(backend="metal", spp=32, seed=42, aovs="geometry")
            converted = work/"field.mote"
            converted.write_bytes(subprocess.check_output([cli,"import-gltf",source]))
            for tag,flags in [("scene",["--frame","scene","--yaw","11"]),
                              ("object",["--frame","selection","--target","245"])]:
                view = json.loads(subprocess.check_output([cli,"navigate",converted,*flags]))
                assert json.loads((work/(tag+".json")).read_bytes()) == view["camera"]
            print("Field cached frame and selection equal independent CLI scans PASS")
            direct(work,"Field",source,**settings)
            replay(work,[("Field",source,settings)])
            return
        if os.environ.get("MOTE_FINISH_CHECK") == "1":
            capture = root/"build/app-captures"
            capture.mkdir(exist_ok=True)
            shutil.copyfile(work/"finish-sheet.png",capture/"Finish.png")
            (work/"result.json").write_text('{"width":640,"height":480}')
            shutil.copyfile(work/"baseline.rgba",work/"frame.rgba")
            subprocess.run([cli,"finish",work,"--output",work/"display","--denoise","metal","--mix","75","--exposure",".5"],
                           check=True,timeout=30,stdout=subprocess.DEVNULL)
            for ext in ("png","rgba"):
                assert (work/("finish-frame."+ext)).read_bytes()==(work/"display"/("frame."+ext)).read_bytes()
            print("Finish app matches CLI display and linear data PASS")
        render_set = work/"render-set"
        preset = render_set/"render.motepreset"
        opts = json.loads(preset.read_bytes())["settings"]
        assert opts["spp"] == 24 and opts["aovs"] == "all" and opts["width"] == 192
        assert (opts["seed_mode"],opts["filter"],opts["filter_radius"]) == ("per_frame","tent",900)
        original = render_set/"scene.mote"
        assert json.loads(original.read_bytes()) == dict(json.loads(studio.read_bytes()), width=192, height=144)
        subprocess.run([cli,"render",original,"--preset",preset,"--output",work/"preset-replay"],
                       check=True,stdout=subprocess.DEVNULL,timeout=30)
        expected = {f.name:f.read_bytes() for f in (work/"preset-replay").glob("frame.*")}
        assert {"frame.stats","frame.geom","frame.rgba","frame.png"} <= expected.keys()
        assert expected == {f.name:f.read_bytes() for f in render_set.glob("frame.*")}
        print("Preset replay matches app render set",sorted(expected),"PASS")
        edited = json.loads(studio.read_text())
        edited.update(width=640, height=480)
        edited["camera"]["shift"] = [.21, -.12]
        scene = work/"edited.mote"
        assert json.loads(scene.read_text()) == edited
        direct(work, "atelier", bundle/"Contents/Resources/Examples/Atelier.mote",
               backend="metal", spp=1024, seed=42, aovs="geometry")
        atelier = bundle/"Contents/Resources/Examples/Atelier.mote"
        pose = json.loads(subprocess.check_output([cli,"navigate",atelier,"--yaw","15","--pan-x",".08","--dolly",".92"]))
        view = work/"explore.mote"
        view.write_text(json.dumps(dict(json.loads(atelier.read_text()),camera=pose["camera"])))
        direct(work, "explore", view, backend="metal", width=640, height=400, spp=256, seed=42, aovs="geometry")
        cases = [
            ("baseline", studio, dict(backend="metal", width=640, height=480, spp=128, seed=42, aovs="geometry")),
            ("edited", scene, dict(backend="metal", spp=32, seed=42, aovs="geometry")),
            ("cpu", scene, dict(backend="cpu", width=160, height=120, spp=4, seed=42, aovs="geometry")),
            ("adaptive", scene, dict(backend="metal", width=160, height=120, spp=64,
                                    seed=97, noise_permille=50, sampler="independent", aovs="none")),
        ]
        if (work/"glaze.mote").exists():
            direct(work, "glaze", work/"glaze.mote", backend="metal", spp=32, seed=42, aovs="geometry")
        for name, source, settings in cases:
            direct(work, name, source, **settings)
        if (bundle/"Contents/MacOS/mote-render-usd").is_file():
            direct(work, "usd", work/"studio.usda", backend="metal", spp=32, seed=42, aovs="geometry")
            direct(work, "usd-reeds", work/"reeds.usda", backend="metal", spp=32, seed=42, aovs="geometry")
        fold = work/"fold.3ds"
        native = json.loads(subprocess.check_output([cli,"import-3ds",fold]))
        assert native == json.loads((work/"baked.mote").read_text())
        view = json.loads(subprocess.check_output([cli,"navigate",work/"baked.mote","--frame","selection",
                         "--target","0","--yaw","25","--pitch","-12","--pan-x",".03","--pan-y","-.04","--dolly",".92"]))
        assert json.loads((work/"framed.mote").read_text()) == dict(native, camera=view["camera"])
        settings = dict(backend="metal", spp=32, seed=42, aovs="geometry")
        direct(work, "fold", fold, **settings)
        direct(work, "framed", work/"framed.mote", **settings)
        knot = work/"Knot.3ds"
        direct(work, "Knot", knot, **settings)
        cases.extend([("fold",fold,settings), ("Knot",knot,settings)])
        for file in ("Arcade.obj","Cards.gltf","Galleria.glb"):
            source = work/file
            name = source.stem
            kind = "import-obj" if source.suffix == ".obj" else "import-gltf"
            snapshot = json.loads(subprocess.check_output([cli,kind,source]))
            assert snapshot == json.loads((work/(name+".mote")).read_text())
            direct(work,name,source,**settings)
            cases.append((name,source,settings))
            if name != "Arcade" and (work/"glaze.mote").exists():
                label = name+"-surface"
                copy = work/(label+".mote")
                doc = json.loads(copy.read_bytes())
                material = snapshot["materials"][0 if name=="Cards" else 3]
                params = material["inputs"]
                params.update(coat_weight=.65, geometry_thin_walled=True, geometry_tangent=[1,0,0])
                for key,val in [("base_color",[.06,.34,.78]),("base_metalness",.25),("specular_roughness",.58)]:
                    if name=="Cards":
                        node = params[key]["node"]
                        material["nodes"][node]["inputs"]["in2"] = val
                    else:
                        params[key] = val
                assert doc == snapshot
                direct(work,label,copy,**settings)
                cases.append((label,source,settings))
        replay(work,cases)


if __name__ == "__main__":
    if "--bundle" in sys.argv:
        bundle = Path(sys.argv[sys.argv.index("--bundle") + 1]).resolve(strict=True)
    run()
