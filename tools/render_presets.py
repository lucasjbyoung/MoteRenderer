"""Portable settings. MCP clients choose labels only, never filesystem paths."""
import json
import os
from pathlib import Path
import tempfile
import uuid


class Library:
    def __init__(self, spec, cli, scratch, pinned, store):
        self.spec = spec
        self.cli = cli
        self.scratch = scratch / "input.motepreset"
        self.store = store.resolve(strict=True) if store else None
        self.saved = {}
        self.fixed = {item["name"]: item for item in spec["builtins"]}
        self.defaults = {k: v["default"] for k, v in spec["document"]["properties"]["settings"]["properties"].items()
                         if "default" in v}
        self.defaults["format"] = "all"
        if self.store and not self.store.is_dir():
            raise ValueError("Expected a dedicated preset directory")
        for path in pinned:
            doc = json.loads(cli("preset-check", path))
            if doc["name"] in self.fixed:
                raise ValueError("Duplicate preset name")
            self.fixed[doc["name"]] = doc
        if self.store:
            for path in sorted(self.store.glob("*.motepreset")):
                if path.is_symlink() or not path.is_file() or path.stat().st_size > spec["max_bytes"]:
                    raise ValueError("Unsupported file in preset store")
                data = path.read_bytes()
                doc = self.check(data)
                name = doc["name"]
                if name in self.fixed or name in self.saved or len(self.saved) >= spec["max_saved"]:
                    raise ValueError("Duplicate or excessive presets")
                self.saved[name] = (doc, path, data)

    def check(self, data):
        self.scratch.write_bytes(data)
        return json.loads(self.cli("preset-check", self.scratch))

    def catalogue(self):
        return dict(read_only=list(self.fixed), saved=sorted(self.saved), persistent=self.store is not None)

    def lookup(self, name):
        if name in self.fixed:
            return self.fixed[name]
        if name not in self.saved:
            raise ValueError("Unknown preset")
        return self.saved[name][0]

    def merge(self, name, overrides, scene_size):
        settings = dict(self.lookup(name)["settings"] if name is not None else self.defaults)
        if ("width" in overrides) != ("height" in overrides):
            raise ValueError("Specify width and height together")
        if scene_size:
            if "width" in overrides:
                raise ValueError("Do not combine scene size with fixed dimensions")
            for k in ("width", "height"):
                settings.pop(k, None)
        settings.update(overrides)
        return settings

    def action(self, args):
        action = args["action"]
        name, dry = args.get("name"), args.get("dry_run", False)
        fields = set(args) - {"action"}
        if action == "list" and not fields:
            return self.catalogue()
        if action == "inspect" and fields == {"name"}:
            return dict(document=self.lookup(name))
        if action not in ("save", "remove"):
            raise ValueError("Unexpected preset arguments")
        if action == "remove":
            if fields - {"name", "dry_run"} or name not in self.saved:
                raise ValueError("Expected the name of a saved preset")
            doc = self.saved[name][0]
        else:
            if "document" in args:
                if fields - {"document", "dry_run", "replace"}:
                    raise ValueError("Supply a document or preset controls separately")
                doc = args["document"]
            else:
                if not name:
                    raise ValueError("Provide a name for the preset")
                settings = self.merge(args.get("base"), args.get("settings", {}), args.get("scene_size", False))
                doc = dict(version=1, name=name, settings=settings)
            data = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
            doc = self.check(data)
            name = doc["name"]
            if name in self.fixed or (name in self.saved) != args.get("replace", False):
                raise ValueError("Choose a new name or explicitly replace a saved preset")
            if name not in self.saved and len(self.saved) >= self.spec["max_saved"]:
                raise ValueError("Preset library is full")
        if not dry:
            path = None
            if self.store:
                if name in self.saved:
                    _, path, before = self.saved[name]
                    if path.is_symlink() or not path.is_file() or path.stat().st_size != len(before) or path.read_bytes() != before:
                        raise ValueError("Preset changed on disk. Reload the catalogue before editing.")
                else:
                    path = self.store / (str(uuid.uuid4())+".motepreset")
                if action == "remove":
                    path.unlink()
                else:
                    with tempfile.NamedTemporaryFile(dir=self.store, delete=False) as f:
                        temp = Path(f.name)
                        try:
                            f.write(data)
                            f.flush()
                            os.replace(temp, path)
                        finally:
                            temp.unlink(missing_ok=True)
            if action == "remove":
                del self.saved[name]
            else:
                self.saved[name] = (doc, path, data)
        return dict(document=doc, dry_run=dry, **self.catalogue())
