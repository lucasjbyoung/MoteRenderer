"""Compose an original test image into a Y-up light fixture."""
from pathlib import Path
import shutil
import sys


def compose(folder, image):
    fixtures=Path(__file__).resolve().parents[1]/"fixtures"
    if not (folder/"studio.usda").exists():
        shutil.copyfile(fixtures/"studio.usda",folder/"studio.usda")
    shutil.copyfile(image,folder/"sky.exr")
    template=(fixtures/"dome.usda").read_text()
    stage=folder/"hdr.usda"
    stage.write_text(template.replace('token inputs:texture:format',
                    'asset inputs:texture:file = @sky.exr@\n        token inputs:texture:format'))
    return stage


if __name__=="__main__":
    compose(Path(sys.argv[1]),Path(sys.argv[2]))
