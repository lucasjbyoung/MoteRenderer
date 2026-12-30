"""Extract the Swift App Intents catalogue for the Make-built Mac application."""
import json
from pathlib import Path
import plistlib
import subprocess
import tempfile


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def verify(app):
    path = app/"Contents/Resources/Metadata.appintents/extract.actionsdata"
    catalog = json.loads(path.read_bytes())
    action = catalog["actions"]["RenderMoteFrame"]
    params = {p["name"]: p for p in action["parameters"]}
    if not (action["isDiscoverable"] and not action["openAppWhenRun"]
            and action["fullyQualifiedTypeName"] == "Mote.RenderMoteFrame"
            and set(params) == {"scene", "preset", "frame"} and params["scene"]["isInput"]
            and action["outputType"] == params["scene"]["valueType"]
            and "com.apple.link.systemProtocol.ProgressReporting" in action["systemProtocols"]
            and params["frame"]["isOptional"] and params["preset"]["dynamicOptionsSupport"]):
        raise ValueError("Incomplete Render Mote Frame action")
    # Xcode emits 2 for requiresLocalDeviceAuthentication. Verify the actual
    # extracted policies as well as discovery, phrase interpolation and types.
    tiles = {s["actionIdentifier"]: s for s in catalog["autoShortcuts"]}
    voice = {"PreviewMoteFavourite": ("Preview my favourite in ", action["outputType"]),
             "CheckMoteProgress": ("Check my render in ", params["preset"]["valueType"])}
    for name, (prompt, output_type) in voice.items():
        tile = tiles[name]
        phrases = [p["key"] for p in tile["phraseTemplates"]]
        spec = catalog["actions"][name]
        if not (spec["isDiscoverable"] and not spec["openAppWhenRun"] and not spec["parameters"]
                and spec["authenticationPolicy"] == 2 and spec["outputType"] == output_type
                and tile["shortTitle"]["key"] and tile["systemImageName"]
                and prompt + "${applicationName}" in phrases and len(set(phrases)) == 2
                and all(p.count("${applicationName}") == 1 for p in phrases)):
            raise ValueError(f"Incomplete App Shortcut {name}")
    entity = catalog["entities"]["MoteRenderJob"]
    fields = {p["identifier"] for p in entity["properties"]}
    query = catalog["queries"]["RenderJobQuery"]
    if not (query["defaultQueryForEntity"] and query["entityType"] == "MoteRenderJob"
            and entity["defaultQueryIdentifier"] == "Mote.RenderJobQuery"
            and fields == {"identifier", "scene", "preset", "state", "completed", "total", "reused",
                           "failed", "frame", "percent", "error", "start", "end", "step"}):
        raise ValueError("Incomplete Mote job query or properties")
    job = {"entity": {"wrapper": {"typeName": "MoteRenderJob"}}}
    file = action["outputType"]
    expected = {
        "RunMoteWorkflow": ("scene workflow destination", job),
        "StartMoteRange": ("scene preset destination start end step retries keepGoing", job),
        "GetMoteRenderStatus": ("job waitSeconds", job),
        "ControlMoteRender": ("job command", job),
        "GetMoteRenderFrame": ("job frame raw", file),
        "GetMoteContactSheet": ("job page", file),
        "RevealMoteRender": ("job", None),
    }
    for name, (keys, result) in expected.items():
        spec = catalog["actions"][name]
        inputs = {p["name"]: p for p in spec["parameters"]}
        primary = inputs["job" if "job" in inputs else "scene"]
        if not (spec["isDiscoverable"] and not spec["openAppWhenRun"] and set(inputs) == set(keys.split())
                and spec.get("outputType") == result and primary["isInput"]
                and primary["valueType"] == (job if "job" in inputs else file)):
            raise ValueError(f"Incomplete {name} action")
        if name == "RunMoteWorkflow" and not (
                "public.json" in json.dumps(inputs["workflow"]["typeSpecificMetadata"])
                and "public.folder" in json.dumps(inputs["destination"]["typeSpecificMetadata"])):
            raise ValueError("Invalid workflow file or destination")
        if name == "StartMoteRange" and not (inputs["preset"]["dynamicOptionsSupport"]
                and "public.folder" in json.dumps(inputs["destination"]["typeSpecificMetadata"])):
            raise ValueError("Invalid range preset or destination")
    commands = next(e for e in catalog["enums"] if e["identifier"] == "RangeOperation")
    if {op["identifier"] for op in commands["cases"]} != {"pause", "resume", "cancel"}:
        raise ValueError("Incomplete range controls")


def extract(app=Path("build/Mote.app")):
    contents = app.resolve()/"Contents"
    info = plistlib.loads((contents/"Info.plist").read_bytes())
    binary = contents/"MacOS/Mote"
    target = output("xcrun", "vtool", "-show-build", binary).split("minos")[1].split()[0]
    with tempfile.TemporaryDirectory(dir="build/app") as tmp:
        sources, values = (Path(tmp)/name for name in ["sources", "values"])
        sources.write_text("".join(f"{p.resolve()}\n" for p in sorted(Path("app").glob("*.swift"))))
        values.write_text(str(Path("build/app/Mote.swiftconstvalues").resolve())+"\n")
        subprocess.run([
            "xcrun", "appintentsmetadataprocessor", "--module-name", "Mote",
            "--toolchain-dir", Path(output("xcrun", "-f", "swiftc")).parents[2],
            "--sdk-root", output("xcrun", "--show-sdk-path"),
            "--xcode-version", output("xcodebuild", "-version").split()[-1],
            "--platform-family", "macOS", "--deployment-target", target,
            "--target-triple", f"arm64-apple-macosx{target}", "--source-file-list", sources,
            "--swift-const-vals-list", values, "--output", contents/"Resources",
            "--binary-file", binary, "--bundle-identifier", info["CFBundleIdentifier"],
            "--compile-time-extraction", "--deployment-aware-processing", "--force"
        ], check=True)
    verify(app)


if __name__ == "__main__":
    extract()
