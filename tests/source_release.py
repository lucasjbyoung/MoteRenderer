"""Offline source release rehearsal using real commits and an in-memory GitHub."""

import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import source_release as release

head = release.git("rev-parse", "HEAD")
chain = release.history(head)
assert chain and chain[-1] == head
assert release.history(release.BASE) == []
assert release.git("rev-parse", chain[0] + "^") == release.BASE


def fails(fn, reason):
    try:
        fn()
    except ValueError as error:
        assert reason in str(error), error
    else:
        raise AssertionError(reason)


with tempfile.TemporaryDirectory() as folder:
    out = Path(folder) / "assets"
    meta = release.prepare(head, out)
    assert meta["commit"] == head and len(meta["guide"]["chapters"]) >= 70
    assert meta == json.loads((out / release.MANIFEST).read_bytes())
    assert meta["pdf_sha256"] == release.sha(out / "Mote-User-Guide.pdf")
    assert {f.name for f in out.iterdir()} == {
        "Mote-Scene.mcpb",
        "Mote-Examples.mcpb",
        "Drift-Review.json",
        "Mote-User-Guide.pdf",
        "Mote-Documentation.zip",
        "SHA256SUMS",
        "mote-release.json",
    }
    assert (out / "SHA256SUMS").read_text() == "".join(
        f"{release.sha(p)}  {p.name}\n"
        for p in sorted(out.iterdir())
        if p.name != "SHA256SUMS"
    )
    with zipfile.ZipFile(out / "Mote-Documentation.zip") as docs:
        assert docs.read("REVISION.txt").decode().strip() == head
        assert "docs/USER_GUIDE.md" in docs.namelist()
        assert all(
            f.endswith(".md") or f in ("LICENSE", "REVISION.txt")
            for f in docs.namelist()
        )

first = int(release.git("rev-list", "--first-parent", "--count", release.BASE)) + 1
ids = ["a" * 40, "b" * 40]
tags = [f"v0.1.0-source.{n}" for n in range(first, first + 2)]
rows = {}
edits = []


def mock_prepare(commit, out):
    out.mkdir()
    (out / "asset").write_text(commit)
    return dict(tag=tags[ids.index(commit)], guide=meta["guide"], summary="Test")


def mock_gh(command, tag, *args):
    if command == "create":
        assert tag not in rows and "--draft" in args
        rows[tag] = dict(
            draft=True, target_commitish=args[args.index("--target") + 1], assets=[]
        )
    elif command == "upload":
        assert rows[tag]["draft"] and len(args) == 2
        rows[tag]["assets"] = [
            dict(name="asset", digest="sha256:" + release.sha(args[0]))
        ]
    elif command == "edit":
        assert rows[tag]["draft"] and "--draft=false" in args
        rows[tag]["draft"] = False
        edits.append((tag, args[-1]))
    else:
        raise AssertionError(command)
    return "Mock " + command


def mock_git(command, *args):
    if command == "rev-parse":
        return ids[tags.index(args[0].split("/")[-1].split("^")[0])]
    assert command == "rev-list"
    return str(first - 1)


with (
    patch.dict(
        os.environ,
        dict(
            GITHUB_REPOSITORY=release.REPO,
            GITHUB_REF="refs/heads/main",
            GITHUB_SHA=head,
            GITHUB_ACTIONS="true",
        ),
    ),
    patch.multiple(
        release,
        releases=lambda: rows,
        gh=mock_gh,
        prepare=mock_prepare,
        history=lambda _: ids,
        git=mock_git,
    ),
):
    fails(lambda: release.publish("bad"), "main workflow")
    run = lambda: release.publish(head)
    run()
    run()
    assert edits == [(tag, "--latest=true") for tag in tags]
    draft = rows[tags[0]]
    draft["draft"] = True
    draft["target_commitish"] = ids[1]
    fails(run, "draft target")
    draft["target_commitish"] = ids[0]
    draft["assets"] = [dict(name="Mote.app")]
    fails(run, "Unrecognised")
    draft["assets"] = []
    with patch.object(release, "gh", lambda *a: None):
        fails(run, "asset digests")
    run()
    assert edits[-1] == (tags[0], "--latest=false") and len(edits) == 3
print("Source release PASS", meta["tag"], len(chain), "main commits since baseline")
