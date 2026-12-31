"""Prepare source-only GitHub releases. Local runs never publish by default."""

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import guide
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPO = "lucasjbyoung/MoteRenderer"
# Last main commit before the automatic source release policy.
BASE = "4c9055192f6356053c6d7d3d66e16a5be6a5b229"
ASSETS = (
    "output/pdf/Mote-User-Guide.pdf",
    "mcp/Mote-Scene.mcpb",
    "mcp/Mote-Examples.mcpb",
    "fixtures/Drift-Review.json",
)
MANIFEST = "mote-release.json"
READ_DELAYS = (0, 1, 2, 4, 8, 16)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def history(head):
    # Reconcile the full first-parent range. Actions may coalesce pending
    # pushes, and a single push can contain more than one main commit.
    commits = git("rev-list", "--first-parent", head).splitlines()
    if BASE not in commits:
        raise ValueError("Expected full main history including the release baseline")
    return list(reversed(commits[: commits.index(BASE)]))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(commit, out):
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Expected a full commit ID")
    number = int(git("rev-list", "--first-parent", "--count", commit))
    tag = f"v0.1.0-source.{number}"
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as folder:
        tree = Path(folder)
        # Read only the tracked version of each deliverable. Never include
        # build/, screenshots from the desktop, signing data or untracked files.
        names = [
            *ASSETS,
            "README.md",
            "LICENSE",
            "docs",
            "tools/guide.py",
            "tools/mcp_config.py",
            "tools/mote_mcp.py",
        ]
        archive = tree / "tracked.zip"
        subprocess.run(
            ["git", "archive", "--format=zip", "-o", archive, commit, "--", *names],
            cwd=ROOT,
            check=True,
        )
        with zipfile.ZipFile(archive) as files:
            files.extractall(tree)
        # Use that revision's chapter metadata, including its image inventory.
        lock = json.loads((tree / "docs/guide.lock.json").read_bytes())
        inputs = [
            "docs/USER_GUIDE.md",
            "tools/guide.py",
            "tools/mcp_config.py",
            "tools/mote_mcp.py",
            *ASSETS,
        ]
        if lock != {name: sha(tree / name) for name in inputs}:
            raise ValueError(f"Stale guide or agent files in {commit}")
        # Never execute historical code with the publishing token. The current
        # parser reads the tracked Markdown using that revision's image list.
        syntax = ast.parse((tree / "tools/guide.py").read_text())
        (shots,) = [
            ast.literal_eval(n.value)
            for n in syntax.body
            if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "SHOTS" for t in n.targets)
        ]
        old_path, old_shots = guide.GUIDE, guide.SHOTS
        try:
            guide.GUIDE, guide.SHOTS = tree / "docs/USER_GUIDE.md", shots
            book = guide.chapters()
        finally:
            guide.GUIDE, guide.SHOTS = old_path, old_shots
        for file in ASSETS:
            shutil.copyfile(tree / file, out / Path(file).name)
        with zipfile.ZipFile(
            out / "Mote-Documentation.zip", "w", compression=zipfile.ZIP_DEFLATED
        ) as docs:
            for name in [
                "README.md",
                "LICENSE",
                *sorted(
                    str(p.relative_to(tree)) for p in (tree / "docs").rglob("*.md")
                ),
            ]:
                docs.writestr(
                    zipfile.ZipInfo(name),
                    (tree / name).read_bytes(),
                    compress_type=zipfile.ZIP_DEFLATED,
                )
            docs.writestr(zipfile.ZipInfo("REVISION.txt"), commit + "\n")
    subject = git("show", "-s", "--format=%s", commit)
    manifest = dict(
        version=1,
        tag=tag,
        commit=commit,
        number=number,
        summary=subject,
        guide=book,
        pdf_sha256=sha(out / "Mote-User-Guide.pdf"),
    )
    (out / MANIFEST).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )
    sums = "".join(f"{sha(p)}  {p.name}\n" for p in sorted(out.iterdir()))
    (out / "SHA256SUMS").write_text(sums)
    return manifest


def release_api(method, release_id=None, **fields):
    path = f"repos/{REPO}/releases"
    if release_id is not None:
        if type(release_id) is not int or release_id <= 0:
            raise ValueError("Invalid release ID")
        path += f"/{release_id}"
    command = ["gh", "api", "--method", method, path]
    if fields:
        command.extend(["--input", "-"])
    return json.loads(subprocess.check_output(
        command, input=json.dumps(fields) if fields else None, text=True
    ))


def releases():
    pages = json.loads(
        subprocess.check_output(
            [
                "gh",
                "api",
                "--paginate",
                "--slurp",
                f"repos/{REPO}/releases?per_page=100",
            ],
            text=True,
        )
    )
    return {row["tag_name"]: row for page in pages for row in page}


def check_draft(row, release_id, tag, commit):
    if (type(release_id) is not int or release_id <= 0 or row["id"] != release_id
            or row["tag_name"] != tag or not row["draft"]
            or row["target_commitish"] != commit):
        raise ValueError(f"Unexpected draft target for {tag}")


def upload(tag, files):
    # gh locates the draft by tag. Only retry a lookup miss, never a failed
    # transfer, a permission error or an unknown response.
    for delay in READ_DELAYS:
        if delay:
            time.sleep(delay)
        result = subprocess.run(
            ["gh", "release", "upload", tag, *files, "--clobber", "--repo", REPO],
            stderr=subprocess.PIPE, text=True,
        )
        if result.returncode == 0:
            return
        if result.stderr.strip().lower() != "release not found":
            raise RuntimeError(f"Upload failed for {tag}: {result.stderr.strip()}")
    raise ValueError(f"Draft {tag} unavailable for upload")


def verify_assets(release_id, tag, commit, expected):
    # The API may briefly report the previous asset set after an upload.
    for delay in READ_DELAYS:
        if delay:
            time.sleep(delay)
        row = release_api("GET", release_id)
        check_draft(row, release_id, tag, commit)
        assets = row["assets"]
        actual = {a["name"]: a.get("digest") for a in assets}
        if len(actual) != len(assets) or actual.keys() - expected.keys():
            raise ValueError("Unrecognised draft assets")
        if actual == expected:
            return
    raise ValueError(f"Release asset digests differ for {tag}")


def publish(head):
    if (
        os.getenv("GITHUB_REPOSITORY") != REPO
        or os.getenv("GITHUB_REF") != "refs/heads/main"
        or os.getenv("GITHUB_ACTIONS") != "true"
        or os.getenv("GITHUB_SHA") != head
    ):
        raise ValueError("Publishing is restricted to the main workflow")
    history_ids = history(head)
    rows = releases()
    published = {tag for tag, row in rows.items() if not row["draft"]}
    first = int(git("rev-list", "--first-parent", "--count", BASE)) + 1
    for number, commit in enumerate(history_ids, first):
        tag = f"v0.1.0-source.{number}"
        if tag in published:
            if git("rev-parse", f"refs/tags/{tag}^{{commit}}") != commit:
                raise ValueError(f"Unexpected published target for {tag}")
            continue
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "assets"
            meta = prepare(commit, out)
            if meta["tag"] != tag:
                raise ValueError("Inconsistent source numbering")
            title = (
                f"Mote source {number} · {meta['guide']['edition'].split(' | ', 1)[-1]}"
            )
            notes = (
                f"{meta['summary']}\n\nSource preview for Apple silicon. Build on macOS with Xcode and Python 3. "
                "There is no Mac installer or Sparkle update in this release.\n\n"
                f"[Build instructions](https://github.com/{REPO}/tree/{commit}#standalone-macos-app) · "
                f"[Measurements](https://github.com/{REPO}/blob/{commit}/docs/RESULTS.md) · "
                "[Searchable guide](https://moterenderer.com/guide/)\n\n"
                "Download the source ZIP or tarball below. SHA256SUMS covers the attached documentation, "
                "scene example, release metadata and source-only MCP launchers."
            )
            # A new draft can be absent from the repository list. Keep the
            # creation response and address that exact draft through publication.
            if tag in rows:
                release_id = rows[tag]["id"]
                info = release_api("GET", release_id)
            else:
                info = release_api(
                    "POST", tag_name=tag, target_commitish=commit,
                    name=title, body=notes, draft=True,
                )
                release_id = info["id"]
            check_draft(info, release_id, tag, commit)
            expected = {p.name: "sha256:" + sha(p) for p in out.iterdir()}
            if any(item["name"] not in expected for item in info["assets"]):
                raise ValueError("Unrecognised draft assets")
            upload(tag, sorted(out.iterdir()))
            verify_assets(release_id, tag, commit, expected)
            # A late retry of an older workflow must not move the website back.
            latest = not any(
                int(t.split(".")[-1]) > number
                for t in published
                if re.fullmatch(r"v0\.1\.0-source\.\d+", t)
            )
            result = release_api(
                "PATCH", release_id, draft=False, make_latest=str(latest).lower()
            )
            if result["id"] != release_id or result["draft"] or result["tag_name"] != tag:
                raise ValueError(f"Unexpected publication response for {tag}")
            print(result["html_url"])
            published.add(tag)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "build/source-release")
    args = parser.parse_args()
    head = git("rev-parse", "HEAD")
    if args.publish:
        publish(head)
    else:
        print(prepare(head, args.output)["tag"])
