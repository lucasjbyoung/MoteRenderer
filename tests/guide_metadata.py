"""Check the plain-text markers shared by the PDF and searchable guide."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from guide import chapter_fields

assert chapter_fields('<!-- example | AI clients | reference -->') == [
    'example', 'AI clients', 'reference']
assert chapter_fields('<!-- example | Start | Sunbreak | Morning light. -->') == [
    'example', 'Start', 'Sunbreak', 'Morning light.']

for marker in (
    'example | AI clients | reference',
    '<!-- example | Start | Sunbreak -->',
    '<!-- example | AI clients | reference | extra -->',
    '<!-- example |  | reference -->',
    '<!-- example | Start | Sunbreak | First --> <!-- Second -->',
    '<!-- example | Start | Sunbreak | <b>Caption</b> -->',
):
    try:
        chapter_fields(marker)
    except ValueError:
        continue
    raise AssertionError(marker)
print('Guide chapter metadata PASS')

# Keep all macOS inspector links pointing at a real searchable topic.
import re
from guide import chapters
topics = {chapter["id"] for chapter in chapters()["chapters"]}
app = Path(__file__).resolve().parents[1]/"app"
links = {link for file in app.glob("*.swift")
         for expr in re.findall(r'\btopic:\s*([^\n)]*)',file.read_text())
         for link in re.findall(r'"([a-z-]+)"',expr)}
assert {"waves","vessel","nested-rough","rough-glass","organise","support","inspector","hair","density","density-motion","fog-velocity","thermal","openvdb","vdb-motion","vdb-fields","vdb-light","local-fog","fog-boundary","fog-pair","fog-overlap","fog-grid-pair","fog-layer-motion","fog-two-grids","fog-pair-motion","global-fog","fire-colour","independent-light","render-region"} <= links
assert links <= topics, links-topics
print("Mac help links PASS",len(links))
