"""Exercise Sparkle installation in a disposable Mac app. No publishing or persistent update key."""
import argparse
from http.server import BaseHTTPRequestHandler,HTTPServer
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from updates import disposable_signer,package

VERSIONS = ("0.1.0","0.1.1-beta.1","0.1.1")


def command(*args,stdout_only=False):
    result = subprocess.run(args,capture_output=True,text=True)
    if result.returncode:
        # Keep account details, certificate names and submission IDs out of the test log.
        raise RuntimeError(f"{Path(args[0]).name} {args[1]} failed ({result.returncode})")
    return result.stdout if stdout_only else result.stdout+result.stderr


def sign_app(app,identity):
    framework = app/"Contents/Frameworks/Sparkle.framework"
    version = framework/"Versions/B"
    for component in ("XPCServices/Downloader.xpc","XPCServices/Installer.xpc","Autoupdate","Updater.app"):
        command("codesign","--force","--options","runtime","--timestamp","--sign",identity,version/component)
    for target in (framework,app):
        command("codesign","--force","--options","runtime","--timestamp","--sign",identity,target)
    metadata = command("codesign","-dvvv",app)
    if not all(field in metadata for field in ("runtime","Timestamp=","Authority=Developer ID Application:")):
        raise RuntimeError("Expected a timestamped Developer ID Application signature")
    command("codesign","--verify","--deep","--strict",app)


def pack(app,zipfile):
    command("ditto","-c","-k","--sequesterRsrc","--keepParent",app,zipfile)


def assess(app,stapled):
    command("codesign","--verify","--deep","--strict",app)
    if stapled:
        command("xcrun","stapler","validate",app)
        if "Notarized Developer ID" not in command("spctl","--assess","--type","execute","-vv",app):
            raise RuntimeError("Gatekeeper did not recognise notarisation")


def notarize(apps,profile,work):
    # Only the three prepared, signed bundles go in the Apple submission.
    archive = work/"clients.zip"
    pack(work/"clients",archive)
    def notary(*args):
        raw = command("xcrun","notarytool",*args,"--keychain-profile",profile,"--output-format","json",stdout_only=True)
        return json.loads(raw)
    start = time.perf_counter()
    submission = notary("submit",archive)["id"]
    print("Submitted private clients for notarisation",flush=True)
    state = notary("wait",submission)["status"]
    if state != "Accepted":
        raise RuntimeError(f"Apple returned {state}. Check notarytool history and log privately.")
    print("Accepted in %.2f s"%(time.perf_counter()-start),flush=True)
    log = work/"result.json"
    command("xcrun","notarytool","log",submission,"--keychain-profile",profile,log)
    result = json.loads(log.read_text())
    print("Notary issues",len(result.get("issues") or []),"ticket entries",len(result.get("ticketContents") or []),flush=True)
    for client in apps:
        command("xcrun","stapler","staple",client)
        assess(client,True)
    print("Tickets stapled and verified",flush=True)


def client(app,sdk,work,identifier,feed,public,build,identity,relaunch):
    bundle = work/"clients"/str(build)/"Mote.app"
    package.stage(app,sdk,bundle,feed,public,VERSIONS[build-1],build,checks=True)
    path = bundle/"Contents/Info.plist"
    info = plistlib.loads(path.read_bytes())
    info["CFBundleIdentifier"] = identifier
    if relaunch and build==3:
        info["MoteProbeRelaunch"] = True
    for field in ("CFBundleDocumentTypes","UTExportedTypeDeclarations","UTImportedTypeDeclarations"):
        info.pop(field,None)
    path.write_bytes(plistlib.dumps(info))
    if identity:
        sign_app(bundle,identity)
    else:
        command("codesign","--force","-s","-",bundle)
    assess(bundle,False)
    return bundle


def exercise(app,sdk,work,identity=None,profile=None,relaunch=False):
    pub,sign = disposable_signer(sdk)
    identifier = "com.moterenderer.Mote.PrivateUpgrade."+uuid.uuid4().hex
    routes = {}
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def do_GET(self):
            requests.append(self.path)
            if self.path not in routes:
                self.send_error(404)
                return
            data,truncate = routes[self.path]
            self.send_response(200)
            self.send_header("Content-Type","application/rss+xml" if self.path.endswith(".xml") else "application/zip")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            if truncate:
                self.wfile.write(data[:len(data)//2])
                self.close_connection = True
            else:
                self.wfile.write(data)

    with HTTPServer(("127.0.0.1",0),Handler,bind_and_activate=False) as server:
        server.server_bind()
        endpoint = f"http://127.0.0.1:{server.server_port}"
        feed = endpoint+"/appcast.xml"
        apps = [client(app,sdk,work,identifier,feed,pub.decode(),n,identity,relaunch) for n in range(1,4)]
        if profile:
            notarize(apps,profile,work)
        archives = []
        for number,target in enumerate(apps,1):
            archive = work/f"Mote-{number}.zip"
            pack(target,archive)
            archives.append(archive)

        def offer(number,phase):
            routes.clear()
            archive = archives[number-1]
            sig = sign(archive)
            channel = "<sparkle:channel>beta</sparkle:channel>" if number == 2 else ""
            xml = work/"appcast.xml"
            xml.write_text(f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:sparkle="http://www.andymatuschak.org/xml-namespaces/sparkle">
<channel><title>Mote private rehearsal</title>
<sparkle:bundleIdentifier>{identifier}</sparkle:bundleIdentifier>
<item><title>Mote {number}</title><sparkle:version>{number}</sparkle:version>
<sparkle:shortVersionString>{VERSIONS[number-1]}</sparkle:shortVersionString>{channel}
<sparkle:minimumSystemVersion>{package.minimum_os(apps[number-1])}</sparkle:minimumSystemVersion>
<description>Private installation test.</description>
<enclosure url="{endpoint}/{archive.name}" {sig} type="application/octet-stream"/></item>
</channel></rss>''')
            sign(xml)
            routes["/appcast.xml"] = (xml.read_bytes(),False)
            data = archive.read_bytes()
            if phase != "missing":
                if phase == "corrupt":
                    data = data[:-1]+bytes([data[-1]^1])
                routes["/"+archive.name] = (data,phase=="interrupted")

        moved = work/"installed"
        command("ditto","-x","-k",archives[0],moved)
        bundle = moved/"Mote.app"
        assess(bundle,bool(profile))
        package.run(app.parent/"mote-render","render",bundle/"Contents/Resources/Examples/Studio.mote",
                    "--spp","128","--aovs","geometry","--format","raw","--output",work/"control",
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        reference = (work/"control/frame.rgba").read_bytes()
        env = dict(os.environ,MOTE_APP_CHECKS=str(moved),PATH="/usr/bin:/bin:/usr/sbin:/sbin")
        for name in list(env):
            if name.startswith(("DYLD_","PXR_","PYTHON")):
                del env[name]

        def version():
            path = bundle/"Contents/Info.plist"
            try:
                info = plistlib.loads(path.read_bytes())
            except FileNotFoundError:
                return 0
            assert info["CFBundleIdentifier"] == identifier
            return int(info["CFBundleVersion"])

        def launch(phase,before,after):
            requests.clear()
            assert version() == before
            start = time.perf_counter()
            proc = subprocess.run([bundle/"Contents/MacOS/Mote","--app-test"],cwd=moved,
                                  env=dict(env,MOTE_HOP=phase),capture_output=True,text=True,timeout=60)
            print(proc.stdout.strip(),requests,flush=True)
            if proc.returncode or f"Private upgrade PASS {phase}" not in proc.stdout:
                raise RuntimeError(f"Test client failed at {phase}")
            if phase in ("missing","interrupted","corrupt"):
                code = 4005 if phase == "corrupt" else 2001
                assert f"Check error SUSparkleErrorDomain {code} " in proc.stdout
            assert "Mote Metal samples=" in proc.stderr+proc.stdout
            assert (moved/(phase+".rgba")).read_bytes() == reference
            if phase not in ("offline","final"):
                assert "/appcast.xml" in requests and f"/Mote-{before+1}.zip" in requests
            deadline = time.monotonic()+60
            while before != after and version() == before and time.monotonic()<deadline:
                time.sleep(.1)
            assert version() == after, "Expected Sparkle to install the offered build"
            assess(bundle,bool(profile))
            print("Build %d -> %d verified in %.2f s"%(before,after,time.perf_counter()-start),flush=True)

        launch("offline",1,1)
        saved, = (moved/"Presets").glob("*.motepreset")
        original = saved.read_bytes()
        server.server_activate()
        worker = threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            for phase,before,after in (("missing",1,1),("interrupted",1,1),("corrupt",1,1),
                                       ("beta",1,2),("restart" if relaunch else "release",2,3)):
                offer(before+1,phase)
                launch(phase,before,after)
                assert saved.read_bytes()==original
        finally:
            server.shutdown()
            worker.join()
        server.server_close()
        if relaunch:
            # The new app is launched solely by Sparkle, without our process environment.
            marker = moved/"reopened.ok"
            deadline = time.monotonic()+45
            while not marker.exists() and time.monotonic()<deadline:
                time.sleep(.1)
            assert marker.read_text()==VERSIONS[2]
            assert (moved/"reopened.rgba").read_bytes()==reference
            print("Sparkle relaunch, preset and linear Metal replay PASS")
        else:
            launch("final",3,3)
        assert saved.read_bytes()==original
        print("Private Sparkle installation and linear replay PASS")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without Python optimisation so all checks are active")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--relaunch",action="store_true",help="Let Sparkle reopen the new app on the last hop")
    parser.add_argument("--developer-id",help="Developer ID Application certificate fingerprint")
    parser.add_argument("--notarize-with",metavar="PROFILE",help="Send private signed test apps to Apple using a Keychain profile")
    args = parser.parse_args()
    if args.notarize_with and not args.developer_id:
        parser.error("Notarisation needs --developer-id")
    if args.developer_id:
        identities = command("security","find-identity","-p","codesigning","-v")
        if args.developer_id not in re.findall(r'\b([0-9A-F]{40}) "Developer ID Application:',identities):
            parser.error("Supply a valid Developer ID Application fingerprint")
    os.umask(0o077)
    package.BUILD.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=package.BUILD) as tmp:
        app,sdk = package.build(Path(tmp),upgrade=True)
        with tempfile.TemporaryDirectory(prefix="mote-private-") as moved:
            exercise(app,sdk,Path(moved),args.developer_id,args.notarize_with,args.relaunch)
