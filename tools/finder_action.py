"""Assemble an optional, read-only macOS action in an unsigned staging bundle."""
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ENTITLEMENTS = ROOT/"app/action/Inspect.entitlements"
PRIVATE_APP = "com.moterenderer.Mote.PrivateAir"


def identity(parent):
    host = parent["CFBundleIdentifier"]
    if host == PRIVATE_APP:
        build = parent["CFBundleVersion"]
        if not build.isascii() or not build.isdecimal() or parent["CFBundleShortVersionString"] != "0.1."+build:
            raise ValueError("Private Finder version must match the preview build")
        return host+".SceneInspector", "Inspect in Mote "+build
    return host+".Inspect", "Inspect in Mote"


def activation():
    source = plistlib.loads((ROOT/"app/Info.plist").read_bytes())
    identifiers = {item for doc in source["CFBundleDocumentTypes"] for item in doc["LSItemContentTypes"]}
    tests = " OR ".join("ANY $file.registeredTypeIdentifiers UTI-CONFORMS-TO '"+item+"'"
                        for item in sorted(identifiers))
    return ("extensionItems.@count == 1 AND SUBQUERY(extensionItems, $item, "
            "$item.attachments.@count == 1 AND SUBQUERY($item.attachments, $file, "
            +tests+").@count == 1).@count == 1")


def configure(app):
    parent = plistlib.loads((app/"Contents/Info.plist").read_bytes())
    identifier, label = identity(parent)
    plugin = app/"Contents/PlugIns/Inspect.appex"
    attributes = dict(NSExtensionServiceAllowsFinderPreviewItem=True,
                      NSExtensionServiceFinderPreviewLabel=label,
                      NSExtensionServiceFinderPreviewIconName="NSActionTemplate",
                      NSExtensionServiceRoleType="NSExtensionServiceRoleTypeViewer",
                      NSExtensionActivationRule=activation())
    info = dict(CFBundleExecutable="Inspect", CFBundleName=label,
                CFBundleDisplayName=label, CFBundlePackageType="XPC!",
                CFBundleIdentifier=identifier,
                CFBundleVersion=parent["CFBundleVersion"], CFBundleIconFile="Mote",
                CFBundleShortVersionString=parent["CFBundleShortVersionString"],
                LSMinimumSystemVersion=parent.get("LSMinimumSystemVersion","15.0"),
                NSExtension=dict(NSExtensionPointIdentifier="com.apple.ui-services",
                                 NSExtensionPrincipalClass="MoteSceneActionController",
                                 NSExtensionAttributes=attributes))
    (plugin/"Contents/Info.plist").write_bytes(plistlib.dumps(info))
    return plugin


def stage(app):
    plugin = app/"Contents/PlugIns/Inspect.appex"
    contents = plugin/"Contents"
    (contents/"MacOS").mkdir(parents=True)
    shutil.copyfile(ROOT/"build/app/Inspect",contents/"MacOS/Inspect")
    (contents/"MacOS/Inspect").chmod(0o755)
    resources = app/"Contents/Resources"
    shutil.copytree(resources/"Shaders",contents/"Resources/Shaders")
    shutil.copyfile(resources/"Mote.icns",contents/"Resources/Mote.icns")
    configure(app)
    subprocess.run(["codesign","--force","--sign","-","--entitlements",ENTITLEMENTS,plugin],check=True)


if __name__ == "__main__":
    stage(ROOT/"build/Mote.app")
