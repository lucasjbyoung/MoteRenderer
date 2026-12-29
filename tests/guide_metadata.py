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
