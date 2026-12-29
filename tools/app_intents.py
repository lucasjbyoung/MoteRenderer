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
    action = json.loads(path.read_bytes())["actions"]["RenderMoteFrame"]
    params = {p["name"]: p for p in action["parameters"]}
    if not (action["isDiscoverable"] and not action["openAppWhenRun"]
            and action["fullyQualifiedTypeName"] == "Mote.RenderMoteFrame"
            and set(params) == {"scene", "preset", "frame"} and params["scene"]["isInput"]
            and action["outputType"] == params["scene"]["valueType"]
            and "com.apple.link.systemProtocol.ProgressReporting" in action["systemProtocols"]
            and params["frame"]["isOptional"] and params["preset"]["dynamicOptionsSupport"]):
        raise ValueError("Incomplete Render Mote Frame action")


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
