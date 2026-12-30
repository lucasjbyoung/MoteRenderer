"""Exercise preview delivery without a Tailscale account or a network connection."""
import json
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import deliver_preview as delivery

MAC = dict(ID="test-node", DNSName="laptop.example.", UserID=3, OS="macOS",
           TailscaleIPs=["100.80.9.8"], Online=True)
STATUS = dict(BackendState="Running", Self=dict(UserID=3), Peer={"one": MAC})
TARGETS = "100.80.9.8 laptop\n"


class TaildropTests(unittest.TestCase):
    def test_pair_and_follow_id(self):
        node, address = delivery.peer(STATUS, TARGETS, name="Laptop")
        self.assertEqual((node, address), ("test-node", "100.80.9.8:"))
        moved = dict(MAC, DNSName="renamed.example.", TailscaleIPs=["100.80.9.9"])
        other = dict(MAC, ID="replacement")
        state = dict(STATUS, Peer={"one": moved, "two": other})
        self.assertEqual(delivery.peer(state, TARGETS+"100.80.9.9 renamed\n", node=node),
                         ("test-node", "100.80.9.9:"))

    def test_no_fallback(self):
        for change in (dict(ID="replacement"), dict(UserID=4), dict(Online=False),
                       dict(OS="iOS"), dict(TailscaleIPs=["100.80.9.10"])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                delivery.peer(dict(STATUS, Peer={"one": dict(MAC, **change)}), TARGETS, node="test-node")
        with self.assertRaises(ValueError):
            delivery.peer(dict(STATUS, Peer={"one":MAC, "two":MAC}), TARGETS, name="laptop")
        with self.assertRaises(ValueError):
            delivery.peer(STATUS, "", node="test-node")

    def test_native_registration(self):
        source = Path(__file__).resolve().parents[1] / "app/Info.plist"
        settings = plistlib.loads(source.read_bytes())
        imports = settings["UTImportedTypeDeclarations"].copy()
        viewers = [dict(item, LSHandlerRank="None") for item in settings["CFBundleDocumentTypes"]
                   if item["CFBundleTypeRole"] == "Viewer"]
        delivery.prepare_scene_registration(settings)
        doc, scene = delivery.scene_registration(settings)
        self.assertEqual(doc["LSHandlerRank"], "Owner")
        self.assertEqual(len(viewers), 14)
        self.assertTrue(any("org.openvdb.vdb" in d["LSItemContentTypes"] for d in viewers))
        self.assertEqual(settings["CFBundleDocumentTypes"], [doc, *viewers])
        self.assertEqual(settings["UTExportedTypeDeclarations"], [scene])
        self.assertEqual(settings["UTImportedTypeDeclarations"], imports)
        for key in ("CFBundleDocumentTypes", "UTExportedTypeDeclarations"):
            for values in ([], settings[key] * 2):
                with self.assertRaisesRegex(ValueError, "Finder"):
                    delivery.scene_registration(dict(settings, **{key: values}))
        scene["UTTypeTagSpecification"]["public.filename-extension"] = ["wrong"]
        with self.assertRaisesRegex(ValueError, "Finder"):
            delivery.scene_registration(settings)

    def test_numbered_finder_action(self):
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder)/"Air.app"
            plist = app/"Contents/Info.plist"
            (plist.parent/"PlugIns/Inspect.appex/Contents").mkdir(parents=True)
            settings = plistlib.loads((delivery.ROOT/"app/Info.plist").read_bytes())
            plist.write_bytes(plistlib.dumps(settings))
            plugin = delivery.finder_action.configure(app)
            child = plugin/"Contents/Info.plist"
            dev = plistlib.loads(child.read_bytes())
            self.assertEqual(dev["CFBundleDisplayName"], "Inspect in Mote")
            for invalid in [27, "28", True]:
                with self.assertRaises(ValueError):
                    delivery.prepare_private_preview(settings,invalid)
            for n in (28,29):
                delivery.prepare_private_preview(settings,n)
                plist.write_bytes(plistlib.dumps(settings))
                with self.assertRaisesRegex(ValueError,"Finder action"):
                    delivery.verify_action(app,settings)
                delivery.finder_action.configure(app)
                delivery.verify_action(app,settings)
                action = plistlib.loads(child.read_bytes())
                self.assertEqual(action["CFBundleIdentifier"],"com.moterenderer.Mote.PrivateAir.SceneInspector")
                self.assertEqual(action["CFBundleShortVersionString"],f"0.1.{n}")
                self.assertEqual(action["CFBundleDisplayName"],f"Inspect in Mote {n}")
                for key,value in [("CFBundleIdentifier","com.moterenderer.Mote.PrivateAir.Inspect"),
                                  ("CFBundleDisplayName","Inspect in Mote"),("CFBundleVersion","26"),
                                  ("CFBundleShortVersionString","0.1.0")]:
                    child.write_bytes(plistlib.dumps(dict(action, **{key:value})))
                    with self.assertRaisesRegex(ValueError,"Finder action"):
                        delivery.verify_action(app,settings)
                action["NSExtension"]["NSExtensionAttributes"]["NSExtensionServiceFinderPreviewLabel"] = "Old"
                child.write_bytes(plistlib.dumps(action))
                with self.assertRaisesRegex(ValueError,"Finder action"):
                    delivery.verify_action(app,settings)
                delivery.finder_action.configure(app)

    def test_verify_private_app_only(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(delivery, "run") as run:
            extracted = Path(folder)/"extracted"
            app = extracted/"Kit/Mote.app"
            info = app/"Contents/Info.plist"
            info.parent.mkdir(parents=True)
            info.write_bytes(plistlib.dumps(dict(CFBundleIdentifier="com.example.public")))
            with self.assertRaisesRegex(ValueError, "identifier"):
                delivery.verify("mock.zip", extracted)
            info.write_bytes(plistlib.dumps(dict(CFBundleIdentifier="com.moterenderer.Mote.PrivateAir")))
            with self.assertRaisesRegex(ValueError, "Finder"):
                delivery.verify("mock.zip", extracted)
            settings = plistlib.loads((Path(__file__).resolve().parents[1]/"app/Info.plist").read_bytes())
            settings["CFBundleIdentifier"] = "com.moterenderer.Mote.PrivateAir"
            info.write_bytes(plistlib.dumps(settings))
            with self.assertRaisesRegex(ValueError, "rank"):
                delivery.verify("mock.zip", extracted)
            delivery.prepare_private_preview(settings,28)
            for wrong in [settings["CFBundleDocumentTypes"][:1],
                          [settings["CFBundleDocumentTypes"][0],dict(settings["CFBundleDocumentTypes"][1],
                                                                     LSHandlerRank="Owner")]]:
                info.write_bytes(plistlib.dumps(dict(settings, CFBundleDocumentTypes=wrong)))
                with self.assertRaisesRegex(ValueError, "Finder viewer"):
                    delivery.verify("mock.zip", extracted)
            info.write_bytes(plistlib.dumps(settings))
            with self.assertRaisesRegex(ValueError, "Missing numbered"):
                delivery.verify("mock.zip", extracted)
            (app/"Contents/PlugIns/Inspect.appex/Contents").mkdir(parents=True)
            delivery.finder_action.configure(app)
            run.return_value = "accepted"
            with self.assertRaisesRegex(ValueError, "Gatekeeper"):
                delivery.verify("mock.zip", extracted)
            run.reset_mock()
            run.return_value = "source=Notarized Developer ID"
            delivery.verify("mock.zip", extracted)
            self.assertEqual([call.args[0] for call in run.call_args_list],
                             ["ditto", "codesign", "xcrun", "spctl"])
            (extracted/"Mote.app").mkdir()
            with self.assertRaisesRegex(ValueError, "one Mote.app"):
                delivery.verify("mock.zip", extracted)

    @patch("builtins.print")
    def test_dispatch(self, _print):
        transfers = []
        def run(*args):
            if args[:3] == ("git", "config", "--local"):
                return "test-node\n"
            if args == ("tailscale", "status", "--json"):
                return json.dumps(STATUS)
            if args == ("tailscale", "file", "cp", "--targets"):
                return TARGETS
            self.assertEqual(args[:4], ("tailscale", "file", "cp", "--update-interval=0"))
            transfers.append((args[4].name, args[4].read_bytes(), args[5]))
        with tempfile.TemporaryDirectory() as folder, patch.object(delivery, "run", run), \
             patch.object(delivery, "verify") as verify:
            source = Path(folder)/"Motion kit.zip"
            source.write_bytes(b"original")
            delivery.deliver(source, check=True)
            self.assertFalse(transfers)
            verify.side_effect = ValueError("rejected")
            with self.assertRaises(ValueError):
                delivery.deliver(source)
            self.assertFalse(transfers)
            verify.side_effect = lambda *_: source.write_bytes(b"changed")
            delivery.deliver(source)
            self.assertEqual(transfers, [(source.name, b"original", "100.80.9.8:")])


if __name__ == "__main__":
    unittest.main()
