"""Offline source release rehearsal using real commits and an in-memory GitHub."""

import json
import os
from pathlib import Path
from subprocess import CompletedProcess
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

# Exercise the GitHub CLI argument and JSON boundaries without network access.
with patch.object(release.subprocess, "check_output", return_value='{"id":123}') as cli:
    assert release.release_api("POST", draft=True, target_commitish=head)["id"] == 123
    assert cli.call_args.args[0][-3:] == [f"repos/{release.REPO}/releases", "--input", "-"]
    assert json.loads(cli.call_args.kwargs["input"]) == dict(draft=True, target_commitish=head)
    release.release_api("GET", 123)
    assert cli.call_args.args[0][-1].endswith("/releases/123")
    release.release_api("PATCH", 123, draft=False, make_latest="true")
    assert cli.call_args.args[0][-3].endswith("/releases/123")
    fails(lambda: release.release_api("GET", "123"), "Invalid release ID")

with (
    patch.object(release.subprocess, "run") as cli,
    patch.object(release.time, "sleep") as wait,
):
    cli.side_effect = [
        CompletedProcess([], 1, stderr="release not found\n"),
        CompletedProcess([], 0),
        CompletedProcess([], 1, stderr="permission denied"),
    ]
    release.upload(tags[0], ["example"])
    wait.assert_called_once_with(1)
    try:
        release.upload(tags[0], ["example"])
    except RuntimeError as exc:
        assert "permission denied" in str(exc)
    else:
        raise AssertionError("Upload failure ignored")
    assert cli.call_count == 3 and wait.call_count == 1


def mock_prepare(commit, out):
    out.mkdir()
    (out / "asset").write_text(commit)
    return dict(tag=tags[ids.index(commit)], guide=meta["guide"], summary="Test")


def mock_api(method, release_id=None, **fields):
    if method == "POST":
        tag = fields["tag_name"]
        assert tag not in rows and fields["draft"] and release_id is None
        rows[tag] = dict(
            id=101 + tags.index(tag), html_url=f"Mock {tag}", assets=[], **fields
        )
        return rows[tag].copy()
    row = next(r for r in rows.values() if r["id"] == release_id)
    if method == "PATCH":
        assert row["draft"] and fields["draft"] is False
        row["draft"] = False
        edits.append((row["tag_name"], fields["make_latest"]))
    else:
        assert method == "GET" and not fields
    return row.copy()


def mock_upload(tag, files):
    assert rows[tag]["draft"] and len(files) == 1
    rows[tag]["assets"] = [
        dict(name="asset", digest="sha256:" + release.sha(files[0]))
    ]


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
        releases=lambda: rows.copy(),
        release_api=mock_api,
        upload=mock_upload,
        prepare=mock_prepare,
        history=lambda _: ids,
        git=mock_git,
    ),
    patch.object(release.time, "sleep") as sleep,
):
    fails(lambda: release.publish("bad"), "main workflow")
    run = lambda: release.publish(head)
    # Freeze the list for the entire run, even after a successful POST.
    # The first asset read also returns the pre-upload state.
    def delayed(method, release_id=None, **fields):
        row = mock_api(method, release_id, **fields)
        if method == "GET" and not sleep.called:
            row["assets"] = []
        return row

    with patch.object(release, "releases", return_value={}) as listing, patch.object(
        release, "release_api", delayed
    ):
        run()
        listing.assert_called_once()
        sleep.assert_called_once_with(1)
    run()
    assert edits == [(tag, "true") for tag in tags]
    draft = rows[tags[0]]
    draft["draft"] = True
    for override in (dict(id=199), dict(tag_name=tags[1]), dict(draft=False)):
        with patch.object(release, "release_api", return_value={**draft, **override}):
            fails(run, "draft target")
    draft["target_commitish"] = ids[1]
    fails(run, "draft target")
    draft["target_commitish"] = ids[0]
    draft["assets"] = [dict(name="Mote.app")]
    fails(run, "Unrecognised")
    draft["assets"] = []
    sleep.reset_mock()
    with patch.object(release, "upload", lambda *a: None):
        fails(run, "asset digests")
    assert sleep.call_count == 5 and len(edits) == 2
    run()
    assert edits[-1] == (tags[0], "false") and len(edits) == 3
print("Source release PASS", meta["tag"], len(chain), "main commits since baseline")
