"""Private Sparkle discovery. No production key, public feed, installation or external listener."""
from http.server import BaseHTTPRequestHandler,HTTPServer
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import package_mac as package


def disposable_signer(sdk):
    key,pub = subprocess.check_output(["swift","-e",'''
import Foundation
import CryptoKit
let key = Curve25519.Signing.PrivateKey()
print(key.rawRepresentation.base64EncodedString())
print(key.publicKey.rawRepresentation.base64EncodedString())
''']).splitlines()

    def sign(path):
        return subprocess.check_output([sdk/"bin/sign_update","--ed-key-file","-",path],
                                       input=key+b"\n").decode().strip()

    return pub,sign


def exercise(app,sdk,work):
    pub,sign = disposable_signer(sdk)
    requests = []
    feeds = []
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            if self.path!="/appcast.xml" or not feeds:
                self.send_error(404)
                return
            data = feeds.pop(0)
            self.send_response(200)
            self.send_header("Content-Type","application/rss+xml")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with HTTPServer(("127.0.0.1",0),Handler) as server:
        endpoint = f"http://127.0.0.1:{server.server_port}"
        feed = endpoint+"/appcast.xml"
        for url,public in ((feed,pub),("https://example.org/appcast.xml","invalid")):
            try:
                package.validate(url,public,"1.0.0",1)
                raise AssertionError("Bad production settings accepted")
            except ValueError:
                pass
        def make(version,number):
            target = work/str(number)/"Mote.app"
            package.stage(app,sdk,target,feed,pub.decode(),version,number,checks=True)
            return target
        installed = make("0.1.0",1)
        def item(version,number,channel=""):
            target = make(version,number)
            archive = work/f"Mote-{version}.zip"
            package.run("ditto","-c","-k","--sequesterRsrc","--keepParent",target,archive)
            sig = sign(archive)
            assert 'sparkle:edSignature="' in sig and str(archive.stat().st_size) in sig
            return f"""<item><title>Mote {version}</title>
            <sparkle:version>{number}</sparkle:version>
            <sparkle:minimumSystemVersion>{package.minimum_os(target)}</sparkle:minimumSystemVersion>
            <sparkle:shortVersionString>{version}</sparkle:shortVersionString>
            {channel}<description>Private update rehearsal.</description>
            <enclosure url="{endpoint}/{archive.name}" {sig} type="application/octet-stream" /></item>"""
        release = item("0.2.0",2)
        beta = item("0.3.0-beta.1",3,"<sparkle:channel>beta</sparkle:channel>")
        future = beta.replace(f"<sparkle:minimumSystemVersion>{package.minimum_os(installed)}<",
                              "<sparkle:minimumSystemVersion>99.0<").replace(
            "<sparkle:channel>beta</sparkle:channel>","")
        def signed(items,identifier="com.moterenderer.Mote.Rehearsal"):
            path = work/"appcast.xml"
            path.write_text(f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:sparkle="http://www.andymatuschak.org/xml-namespaces/sparkle">
<channel><title>Mote private rehearsal</title>
<sparkle:bundleIdentifier>{identifier}</sparkle:bundleIdentifier>
{items}
</channel></rss>''')
            sign(path)
            return path.read_bytes()
        both = signed(beta+release)
        feeds.extend([both,both,both,signed(future),signed(release,"com.example.Unrelated"),
                      both.replace(b"Private update",b"Changed update")])
        # Run the archived copy from an unrelated working directory with isolated preferences.
        packed = work/"installed.zip"
        package.run("ditto","-c","-k","--sequesterRsrc","--keepParent",installed,packed)
        moved = work/"relocated"
        package.run("ditto","-x","-k",packed,moved)
        bundle = moved/"Mote.app"
        package.run("codesign","--verify","--strict","--deep",bundle)
        home = work/"home"
        home.mkdir()
        env = dict(os.environ,HOME=str(home),CFFIXED_USER_HOME=str(home),MOTE_APP_CHECKS=str(work),
                   PATH="/usr/bin:/bin:/usr/sbin:/sbin")
        for name in list(env):
            if name.startswith(("DYLD_","PXR_","PYTHON")):
                del env[name]
        worker = threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        start = time.perf_counter()
        try:
            proc = subprocess.run([bundle/"Contents/MacOS/Mote","--app-test"],cwd=moved,env=env,
                                  capture_output=True,text=True,timeout=70)
        finally:
            server.shutdown()
            worker.join()
        print(proc.stdout.strip(),requests)
        if proc.returncode:
            print(proc.stderr[-1400:])
        assert proc.returncode==0 and "Update rehearsal PASS" in proc.stdout
        assert not feeds and requests==["/appcast.xml"]*6
        assert "Mote Metal samples=" in proc.stderr+proc.stdout
        package.run(app.parent/"mote-render","render",bundle/"Contents/Resources/Examples/Studio.mote",
                    "--spp","128","--aovs","geometry","--format","raw","--output",work/"control",
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        assert (work/"studio.rgba").read_bytes()==(work/"control/frame.rgba").read_bytes()
        captures = package.ROOT/"build/app-captures"
        captures.mkdir(exist_ok=True)
        shutil.copyfile(work/"settings.png",captures/"Updates.png")
        print("Relocated Metal, Blender finish and CLI replay PASS, %.2f s"%(time.perf_counter()-start))


if __name__=="__main__":
    package.BUILD.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=package.BUILD) as tmp:
        app,sdk = package.build(Path(tmp),checks=True,fetch="--fetch" in sys.argv)
        with tempfile.TemporaryDirectory(prefix="mote-app-") as moved:
            exercise(app,sdk,Path(moved))
