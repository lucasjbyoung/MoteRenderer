"""Deliver a finished private Mac preview to the enrolled Taildrop peer."""
import argparse
import ipaddress
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile

if __package__:
    from . import finder_action
else:
    import finder_action

ROOT = Path(__file__).resolve().parents[1]
SETTING = "mote.taildropNode"


def run(*args):
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        # Keep private device, signing and account details out of logs.
        if args[0] == "git" and "--get" in args and result.returncode == 1:
            raise ValueError("Pair this checkout with --pair before using Taildrop")
        raise ValueError(f"{args[0]} {args[1]} failed ({result.returncode})")
    return result.stdout + result.stderr if args[0] == "spctl" else result.stdout


def peer(status, targets, *, node=None, name=None):
    owner = status.get("Self", {}).get("UserID")
    if status.get("BackendState") != "Running" or not owner:
        raise ValueError("Sign in to Tailscale on this Mac")
    if bool(name) == bool(node):
        raise ValueError("Specify one peer name or a previously paired node")
    peers = (status.get("Peer") or {}).values()
    if name:
        matches = [p for p in peers if p.get("DNSName", "").split(".")[0].casefold() == name.casefold()]
    else:
        matches = [p for p in peers if p.get("ID") == node]
    if len(matches) != 1:
        raise ValueError("No unique match for the selected Mac. Check the destination before pairing again")
    target = matches[0]
    if not target.get("ID") or target.get("UserID") != owner or target.get("OS") != "macOS":
        raise ValueError("Select a Mac on the same Tailscale account")
    if not target.get("Online"):
        raise ValueError("The selected Mac is offline. Retry after it reconnects")
    eligible = {line.split()[0] for line in targets.splitlines() if line.strip()}
    for address in target.get("TailscaleIPs", []):
        if address in eligible and ipaddress.ip_address(address).version == 4:
            return target["ID"], address + ":"
    raise ValueError("The selected Mac has no available IPv4 Taildrop target")


SCENE = "com.moterenderer.scene"


def scene_registration(info):
    """Select the native scene declarations without registering DCC formats."""
    docs = [item for item in info.get("CFBundleDocumentTypes", [])
            if item.get("LSItemContentTypes") == [SCENE] and item.get("CFBundleTypeRole") == "Editor"]
    types = [item for item in info.get("UTExportedTypeDeclarations", [])
             if item.get("UTTypeIdentifier") == SCENE and
             item.get("UTTypeTagSpecification", {}).get("public.filename-extension") == ["mote"]]
    if len(docs) != 1 or len(types) != 1:
        raise ValueError("Missing or ambiguous Finder registration for .mote scenes")
    return docs[0], types[0]


def private_viewers():
    # A sandboxed sender can only open types the receiver accepts. Rank None
    # allows an explicit handoff without competing for the default handler.
    source = plistlib.loads((ROOT/"app/Info.plist").read_bytes())
    return [dict(item, LSHandlerRank="None") for item in source["CFBundleDocumentTypes"]
            if item["CFBundleTypeRole"] == "Viewer"]


def prepare_scene_registration(info):
    """Use on the original unsigned private Air copy, before signing."""
    doc, scene = scene_registration(info)
    info["CFBundleDocumentTypes"] = [dict(doc, LSHandlerRank="Owner"), *private_viewers()]
    info["UTExportedTypeDeclarations"] = [scene]


def prepare_private_preview(info, build):
    """Set the app identity before generating the matching Finder action."""
    if type(build) is not int or build < 28:
        raise ValueError("Expected a numbered preview from build 28 onwards")
    prepare_scene_registration(info)
    info.update(CFBundleIdentifier=finder_action.PRIVATE_APP, CFBundleVersion=str(build),
                CFBundleShortVersionString=f"0.1.{build}")


def verify_action(app, info):
    identifier, label = finder_action.identity(info)
    path = app/"Contents/PlugIns/Inspect.appex/Contents/Info.plist"
    if not path.is_file():
        raise ValueError("Missing numbered Finder action")
    child = plistlib.loads(path.read_bytes())
    attributes = child.get("NSExtension", {}).get("NSExtensionAttributes", {})
    if (child.get("CFBundleIdentifier") != identifier or
            any(child.get(key) != info[key] for key in ("CFBundleVersion","CFBundleShortVersionString")) or
            any(child.get(key) != label for key in ("CFBundleName","CFBundleDisplayName")) or
            attributes.get("NSExtensionServiceFinderPreviewLabel") != label):
        raise ValueError("Finder action identity, version or label does not match the private preview")


def verify(archive, folder):
    run("ditto", "-xk", archive, folder)
    apps = [a for a in folder.rglob("Mote.app") if a.is_dir()]
    if len(apps) != 1:
        raise ValueError("Expected one Mote.app in the preview ZIP")
    app = apps[0]
    info = plistlib.loads((app/"Contents/Info.plist").read_bytes())
    if info.get("CFBundleIdentifier") != finder_action.PRIVATE_APP:
        raise ValueError("Expected the private preview bundle identifier")
    doc, _ = scene_registration(info)
    if doc.get("LSHandlerRank") != "Owner":
        raise ValueError("Private preview must declare its native .mote document rank")
    if info["CFBundleDocumentTypes"] != [doc, *private_viewers()]:
        raise ValueError("Private preview must accept the Finder viewer types at rank None")
    verify_action(app, info)
    run("codesign", "--verify", "--deep", "--strict", app)
    run("xcrun", "stapler", "validate", app)
    if "Notarized Developer ID" not in run("spctl", "--assess", "--type", "execute", "-vv", app):
        raise ValueError("Gatekeeper did not confirm notarisation")


def deliver(source, check=False):
    if not source.is_file() or source.suffix.lower() != ".zip":
        raise ValueError("Select the finished private preview ZIP")
    node = run("git", "config", "--local", "--get", SETTING).strip()
    with tempfile.TemporaryDirectory(prefix="mote-delivery-") as tmp:
        # Verify a stable copy and send those same bytes under the original name.
        archive = Path(tmp)/source.name
        shutil.copyfile(source, archive)
        verify(archive, Path(tmp)/"extracted")
        _, target = destination(node=node)
        if check:
            print("Verified private preview and paired Mac. No transfer requested.")
            return
        run("tailscale", "file", "cp", "--update-interval=0", archive, target)
        print(f"Taildrop completed for {archive.name} ({archive.stat().st_size} bytes)")


def destination(**selector):
    return peer(json.loads(run("tailscale", "status", "--json")),
                run("tailscale", "file", "cp", "--targets"), **selector)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pair", metavar="MAC", help="Save the exact Tailscale machine name's device ID locally")
    mode.add_argument("--check", type=Path, metavar="ZIP", help="Check a trusted local preview without sending")
    mode.add_argument("--send", type=Path, metavar="ZIP", help="Verify and transfer a trusted local preview")
    args = parser.parse_args()
    try:
        if args.pair:
            identity, _ = destination(name=args.pair)
            run("git", "config", "--local", SETTING, identity)
            print("Paired this checkout with the selected Mac.")
        else:
            deliver(args.check or args.send, check=bool(args.check))
    except (OSError, ValueError, plistlib.InvalidFileException) as error:
        parser.exit(1, f"Preview delivery failed. {error}\n")
