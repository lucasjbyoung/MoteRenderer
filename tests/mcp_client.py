"""Independent stdio harness for the Mote CLI and material benchmarks."""
import base64
import json
import select
import time


class Client:
    def __init__(self, proc):
        self.proc = proc
        self.serial = 0

    def send(self, method, params=None, notify=False, error=None):
        msg = dict(jsonrpc="2.0", method=method, params=params or {})
        if not notify:
            self.serial += 1
            msg["id"] = self.serial
        self.proc.stdin.write(json.dumps(msg)+"\n")
        self.proc.stdin.flush()
        if notify:
            return
        assert select.select([self.proc.stdout], [], [], 10)[0], "MCP timeout"
        reply = json.loads(self.proc.stdout.readline())
        assert reply["id"] == self.serial and reply["jsonrpc"] == "2.0"
        if error:
            assert reply["error"]["code"] == error
        else:
            return reply["result"]

    def call(self, name, /, error=False, **args):
        reply = self.send("tools/call", dict(name="mote_"+name, arguments=args))
        assert bool(reply.get("isError")) == error, str(reply)[:200]
        block = reply["content"][0]
        if block["type"] == "image":
            assert block["mimeType"] == "image/png"
            return base64.b64decode(block["data"], validate=True)
        data = json.loads(block["text"])
        if not error and name != "output":
            assert reply["structuredContent"] == data
        return data

    def wait(self, job, progress=False, timeout=10):
        start = time.monotonic()
        previous = 0
        while time.monotonic()-start < timeout:
            status = self.call("status", job=job)
            assert status["completed"] >= previous
            previous = status["completed"]
            if status["state"] != "running" or (progress and previous):
                return status
            time.sleep(.005)
        raise AssertionError("No job progress")

    def read(self, job, fmt, **options):
        if fmt == "png":
            return self.call("output", job=job, format=fmt, **options)
        data = bytearray()
        while True:
            page = self.call("output", job=job, format=fmt, offset=len(data), **options)
            assert page["offset"] == len(data)
            data.extend(base64.b64decode(page["data"], validate=True))
            if page["next"] is None:
                assert len(data) == page["size"]
                return bytes(data)
            assert page["next"] == len(data)

    def snapshot(self, scene, revision=0):
        data=bytearray()
        while True:
            page=self.call("inspect",scene=scene,revision=revision,view="snapshot",offset=len(data))
            assert (page["scene"],page["revision"],page["offset"])==(scene,revision,len(data))
            chunk=base64.b64decode(page["base64"],validate=True)
            assert 0<len(chunk)<=48*1024
            data.extend(chunk)
            if page["next"] is None:
                assert len(data)==page["size"]
                return bytes(data)
            assert page["next"]==len(data)
