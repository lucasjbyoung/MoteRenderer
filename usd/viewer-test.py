"""Executed by upstream testusdview from the repository root."""
def testUsdviewInputFunction(controller):
    from pxr import Gf, Sdf, Usd
    view = controller._stageView
    controller._processEvents()
    assert view.GetCurrentRendererId() == 'HdMoteRendererPlugin'
    stage = controller._dataModel.stage
    stage.SetEditTarget(Usd.EditTarget(stage.GetSessionLayer()))

    def capture(name):
        view.updateGL()
        controller._processEvents()
        assert view._renderer.IsConverged()
        image = controller.GrabViewportShot(cropToAspectRatio=True)
        assert not image.isNull()
        assert image.save('build/' + name + '.png', 'PNG')
        color = image.pixelColor(image.width() // 2, image.height() // 2)
        print('Mote viewport', name, image.width(), image.height(), color.getRgb(), flush=True)
        if name.startswith('usdview-reeds'):
            y=int(.5*image.height())
            row=[image.pixelColor(x,y) for x in range(image.width())]
            width=sum(c.red()>c.green()+20 for c in row)
            print('Mote reeds coverage',width,flush=True)
            return width
        if name.startswith('usdview-beads'):
            y=int(.54*image.height())
            row=[image.pixelColor(x,y) for x in range(image.width())]
            width=sum(c.red()>c.green()+20 for c in row)
            print('Mote bead diameter',width,flush=True)
            return width
        if name.startswith('usdview-swarm'):
            # Count clay pixels on each side. A mask edit swaps which
            # pyramid is present without changing camera or stage time.
            y=int(.67*image.height())
            row=[image.pixelColor(x,y) for x in range(image.width())]
            red=[c.red()>c.green()+20 for c in row]
            counts=(sum(red[:len(row)//2]),sum(red[len(row)//2:]))
            print('Mote swarm silhouettes',counts,flush=True)
            return counts
        if name.startswith('usdview-relief'):
            # Loop smoothing lowers the tip below the centre ray. Measure
            # silhouette width through the body above the floor instead.
            y=int(.64*image.height())
            width=sum(image.pixelColor(x,y).blue()>20 for x in range(image.width()))
            print('Mote relief silhouette',width,flush=True)
            return width
        return color

    reeds=stage.GetPrimAtPath(Sdf.Path('/Studio/Stand/Reeds'))
    if reeds:
        widths=reeds.GetAttribute('widths')
        original=widths.Get()
        before=capture('usdview-reeds')
        assert before>10
        assert widths.Set([.625]*len(original))
        assert capture('usdview-reeds-wide')>before*1.25
        assert widths.Set(original)
        assert capture('usdview-reeds-reset')==before
        return
    beads=stage.GetPrimAtPath(Sdf.Path('/Studio/Beads'))
    if beads:
        widths=beads.GetAttribute('widths')
        before=capture('usdview-beads')
        assert before>10
        assert widths.Set([1.,1.,.75])
        assert capture('usdview-beads-wide')>before*1.7
        assert widths.Set([1.,.5,.75])
        assert capture('usdview-beads-reset')==before
        return
    field=stage.GetPrimAtPath(Sdf.Path('/Studio/Field'))
    if field:
        mask=field.GetAttribute('invisibleIds')
        before=capture('usdview-swarm')
        assert min(before)>10
        assert mask.Set([15,42])
        left,right=capture('usdview-swarm-right')
        assert left==0 and right>10
        assert mask.Set([42,55])
        left,right=capture('usdview-swarm-left')
        assert left>10 and right==0
        assert mask.Set([42])
        assert capture('usdview-swarm-reset')==before
        return
    relief=stage.GetPrimAtPath(Sdf.Path('/Studio/Clay/Relief'))
    if relief:
        control=relief.GetAttribute('inputs:scale')
        before=capture('usdview-relief')
        assert control.Set(1.75)
        after=capture('usdview-relief-edit')
        assert before>0 and after>before*1.1
        assert control.Set(.75)
        assert capture('usdview-relief-reset')==before
        mesh=stage.GetPrimAtPath(Sdf.Path('/Studio/Stand/Pyramid'))
        assert mesh.GetAttribute('subdivisionScheme').Set('none')
        assert mesh.GetAttribute('primvars:mote:strategy').Set('adaptive')
        assert mesh.GetAttribute('primvars:mote:target_edge_pixels').Set(80.)
        assert capture('usdview-relief-adaptive')>before
        assert mesh.GetAttribute('subdivisionScheme').Set('loop')
        assert mesh.GetAttribute('primvars:mote:strategy').Set('uniform')
        assert mesh.GetAttribute('primvars:mote:target_edge_pixels').Set(0.)
        assert capture('usdview-relief-uniform')==before
        return
    pigment=stage.GetPrimAtPath(Sdf.Path('/Studio/Clay/Pigment'))
    if pigment:
        control=pigment.GetAttribute('inputs:mix')
        before=capture('usdview-enamel')
        assert before.blue()>before.red()+20
        assert control.Set(0.)
        after=capture('usdview-enamel-edit')
        assert after.red()>after.blue()+20
        assert control.Set(.875)
        assert capture('usdview-enamel-reset').getRgb()==before.getRgb()
        return
    clay = capture('usdview')
    assert clay.red() > clay.green() + 20
    attr = stage.GetPrimAtPath(Sdf.Path('/Studio/Clay/Surface')).GetAttribute('inputs:diffuseColor')
    assert attr.Set(Gf.Vec3f(.05, .55, .2))
    green = capture('usdview-edit')
    assert green.green() > green.red() + 20
    cam = stage.GetPrimAtPath(Sdf.Path('/Studio/Camera')).GetAttribute('xformOp:translate')
    assert cam.Set(Gf.Vec3d(1.3, 1.4, 5))
    moved = capture('usdview-camera')
    assert moved.green() < green.green() * .5
    # Keep the translated camera, shift the gate back over the subject and
    # focus in front of it. On this metre stage focalLength=50 means 5 m.
    lens = stage.GetPrimAtPath(Sdf.Path('/Studio/Camera'))
    assert lens.GetAttribute('horizontalApertureOffset').Set(-13.)
    assert lens.GetAttribute('focusDistance').Set(3.)
    assert lens.GetAttribute('fStop').Set(50.)
    shifted = capture('usdview-lens')
    assert shifted.green() > shifted.red() + 20 and shifted.green() > moved.green() * 1.5
