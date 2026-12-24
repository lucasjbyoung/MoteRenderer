# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Mote Renderer contributors
# Distributed without warranty. See LICENSES/GPL-3.0-or-later.txt.

"""UI check for an already generated Atelier scene. Invoked by the isolated launcher."""
import os
from pathlib import Path
import time
import traceback

import bpy
import numpy as np

start = time.monotonic()
area = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
output = Path(os.environ['MOTE_ATELIER']) / "screen.png"


def check_display():
    try:
        assert area.spaces.active.shading.type == "RENDERED" and bpy.context.scene.render.engine == "MOTE"
        with bpy.context.temp_override(area=area):
            bpy.ops.screen.screenshot_area(filepath=str(output))
        image = bpy.data.images.load(str(output), check_existing=False)
        w, h = image.size
        rgb = np.empty(w*h*4, dtype=np.float32)
        image.pixels.foreach_get(rgb)
        bpy.data.images.remove(image)
        rgb = rgb.reshape(h, w, 4)[:,:,:3]
        clay = rgb[int(h*.5):int(h*.72),int(w*.34):int(w*.41)].mean(axis=(0,1))
        if not clay[0] > 1.2*clay[1] > 1.3*clay[2] or clay[0] < .35:
            assert time.monotonic()-start < 10, ("No terracotta vase", clay)
            return .15
        print("Atelier viewport PASS", clay, flush=True)
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(check_display, first_interval=.9)
