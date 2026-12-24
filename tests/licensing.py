"""Check the declared Blender API boundary without importing any host or SDK."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLENDER = {
    "blender/mote_engine.py", "blender/atelier.py", "bench/cycles.py",
    "tests/blender.py", "tests/atelier_view.py",
}
MODULES = {"bpy", "bpy_extras", "bmesh", "bgl", "blf", "gpu", "gpu_extras", "mathutils"}


def imports_blender(source):
    for statement in ast.walk(ast.parse(source)):
        if isinstance(statement, ast.Import):
            names = [alias.name for alias in statement.names]
        elif isinstance(statement, ast.ImportFrom) and not statement.level:
            names = [statement.module]
        else:
            continue
        if any(name.split(".")[0] in MODULES for name in names):
            return True
    return False


def check():
    readme = (ROOT / "README.md").read_text()
    for name, title in (("LICENSE", "Apache License"),
                        ("LICENSES/GPL-3.0-or-later.txt", "GNU GENERAL PUBLIC LICENSE")):
        text = (ROOT / name).read_text().lstrip()
        assert text.startswith(title) and "END OF TERMS AND CONDITIONS" in text, name
        assert f"]({name})" in readme, name
    scripts = list(ROOT.glob("*.py"))
    for folder in ("bench", "blender", "fixtures", "src", "tests", "tools", "usd"):
        scripts.extend((ROOT / folder).rglob("*.py"))
    detected = set()
    for script in scripts:
        path = script.relative_to(ROOT).as_posix()
        source = script.read_text()
        if imports_blender(source):
            detected.add(path)
        marked = "# SPDX-License-Identifier: GPL-3.0-or-later" in source.splitlines()[:5]
        assert marked == (path in BLENDER), f"Check Blender licence marker in {path}"
    assert detected == BLENDER, f"Review Blender API scope in {sorted(detected ^ BLENDER)}"
    assert all(f"]({path})" in readme for path in BLENDER)
    print(f"Source licences and {len(detected)} Blender API scripts PASS")


if __name__ == "__main__":
    check()
