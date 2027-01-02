"""Publish the same reviewed chapters to a PDF and to a static guide directory."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from html import escape

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / 'docs/USER_GUIDE.md'
BUILD = ROOT / 'build/guide'
OUTPUT = ROOT / 'output/pdf/Mote-User-Guide.pdf'
LOCK = ROOT / 'docs/guide.lock.json'
SITE = 'https://moterenderer.com/guide/'
# Original large Metal renders and real application windows have distinct sources.
RENDERS = {'SunbreakRender':'Sunbreak', 'AlpenglowRender':'Alpenglow', 'DriftRender':'Drift'}
SHOTS = {'LakeWaves','Waterline','FrostedLagoon','LakeGlass','ForestTwoWinds','ForestTwoGrids','ForestLayerMotion','ForestLayer','ForestOverlap','ForestPair','ForestWedge','Corona','Aurora','FireColour','Atmosphere','Beacon','Cinder','Volume','ForestHeat','ForestWind','ForestMotion','ForestRotation','ForestWisps','Compact','Organise','Support','Jobs','Voice','BlenderOutput','Sunbreak','NativeFBX','LakeSelection','LakeExplore','FreeHair','LakeSavePreset','LakePresets',
         'Drift','RangeQueue','ContactSheet','ImageSequence','Movie','LakeProgress','ForestCompare','USDPackage','USDAnimation','GLTFExport','OBJExport','MeshExport','LakeExportTime','Flag','SailMotion','MeshPLY','Wavefront','Mosaic','Inspect','Timings','DriftRender','Tresses','Stillwater','ForestFog','LakeRegion','ForestTint','ForestDensity'}


def chapter_fields(tag):
    # A single metadata comment. Fields contain plain text only.
    if not (tag.startswith('<!-- ') and tag.endswith(' -->')):
        raise ValueError('Expected a guide chapter marker')
    text = tag[5:-4]
    fields = text.split(' | ')
    if ('<' in text or '>' in text or '--' in text or
            len(fields) not in (3, 4) or any(not field.strip() for field in fields) or
            (fields[2] == 'reference') != (len(fields) == 3)):
        raise ValueError('Invalid guide chapter metadata')
    return fields


def chapters():
    header, *sections = GUIDE.read_text().strip().split('\n## ')
    entries = []
    for section in sections:
        title, tag, *body = [s.strip() for s in section.strip().splitlines() if s.strip()]
        key, group, shot, *alt = chapter_fields(tag)
        assert re.fullmatch('[a-z-]+',key) and all(x['id'] != key for x in entries)
        if shot=='reference':
            assert body[-1].startswith('> ') and not alt
            blocks=[]
            code=None
            for line in body[1:-1]:
                if line.startswith('```'):
                    if code is None: code=[]
                    else:
                        blocks.append(['code','\n'.join(code)])
                        code=None
                elif code is not None: code.append(line)
                elif line.startswith('### '): blocks.append(['heading',line[4:]])
                else: blocks.append(['paragraph',line])
            assert code is None and blocks
            entries.append(dict(id=key,group=group,title=title,intro=body[0],blocks=blocks,tip=body[-1][2:]))
            continue
        caption,=alt
        assert shot in SHOTS and len(body)==5 and body[-1].startswith('> ')
        assert all(body[i].startswith(f'{i}. ') for i in range(1,4))
        assert all(line.count('**')%2==0 for line in body)
        entries.append(dict(id=key,group=group,title=title,shot=shot,caption=caption,
                            intro=body[0],steps=[s[3:] for s in body[1:4]],tip=body[-1][2:]))
    assert {item['shot'] for item in entries if 'shot' in item}==SHOTS
    # Keep the same chapter order online and in print. Each contents
    # page owns the chapter links and return destinations in its section.
    ids = [a["id"] for a in entries]
    production, connections = ids.index("animation"), ids.index("automation")
    assert 0 < production < connections < len(entries)
    assert max(production, connections-production, len(entries)-connections) <= 40
    assert all(i >= connections for i,item in enumerate(entries)
               if item['group'] in {'Automation','AI clients','AI agents','3D software'})
    return dict(edition=header.strip().splitlines()[-1],chapters=entries,
                production=production,connections=connections)


def render(book,folder):
    from PIL import Image
    from reportlab import rl_config
    # Store the original JPEG streams directly, without ASCII85 expansion.
    rl_config.useA85 = False
    from reportlab.lib.colors import HexColor
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import Paragraph
    from reportlab.lib.utils import ImageReader
    from io import BytesIO
    W,H = 660,924
    c = Canvas(str(folder/OUTPUT.name),pagesize=(W,H),invariant=1,pageCompression=1)
    c.setTitle('Mote User Guide')
    c.setAuthor('Mote Renderer')
    ink, grey, accent, lilac = '#191925','#515168','#5B44B9','#BFAFFF'
    def text(x,y,s,size,color=ink,font='Helvetica',right=False):
        c.setFillColor(HexColor(color))
        c.setFont(font,size)
        (c.drawRightString if right else c.drawString)(x,H-y,s)
    def box(x,y,w,h,color,r=0):
        c.setFillColor(HexColor(color))
        c.roundRect(x,H-y-h,w,h,r,fill=1,stroke=0)
    def para(x,y,width,s,size=13,lead=18,color=ink):
        html = re.sub(r'\*\*(.+?)\*\*',r'<b>\1</b>',escape(s))
        html = re.sub(r'\[([^\]]+)\]\((https://[^)]+)\)',r'<link href="\2" color="#5740AB"><u>\1</u></link>',html)
        p = Paragraph(html,ParagraphStyle('body',fontName='Helvetica',fontSize=size,
                                         leading=lead,textColor=HexColor(color)))
        _,h=p.wrap(width,H)
        p.drawOn(c,x,H-y-h)
        return y+h
    def link(name,x,y,w,h):
        c.linkRect('',name,(x,H-y-h,x+w,H-y),relative=0,thickness=0)
    def shot(key,y,maxh):
        raw = (ROOT/'build/guide-frames'/RENDERS[key]/'frame.png' if key in RENDERS
               else ROOT/'build/app-captures'/f'{key}.png')
        subprocess.run(['cwebp','-quiet','-q','91','-m','4','-sharp_yuv',str(raw),
                        '-o',str(folder/f'{key}.webp')],check=True)
        with Image.open(raw) as image:
            w,h=image.size
            if key in RENDERS and (w,h)!=(2048,1152):
                raise ValueError(f'Expected a 2048 × 1152 Mote render for {key}')
            scale=min(572/w,maxh/h)
            buf=BytesIO()
            image.convert('RGB').save(buf,'JPEG',subsampling=0,quality=90,optimize=True)
            c.drawImage(ImageReader(buf),(W-w*scale)/2,H-y-h*scale,w*scale,h*scale)
    # Split the directory into two illustrated spreads. The page numbers
    # in the footer include these pages. Topic numbers match the website.
    pages=[('home','User Guide','Rendering','SunbreakRender','Sunbreak   /   Forest light and local mist'),
           ('production','Production','Motion and output','DriftRender','Drift   /   Particles in shallow focus'),
           ('connections','Connections','Pipelines, AI and 3D software','AlpenglowRender','Alpenglow   /   A sail reflected in mountain water')]
    limits = [0,book['production'],book['connections'],len(book['chapters'])]
    contents = {}
    for side,(key,title,label,hero,caption) in enumerate(pages):
        c.bookmarkPage(key)
        c.addOutlineEntry(label,key)
        box(0,0,W,H,'#111119')
        text(42,54,'M O T E     /     R E N D E R E R',12,lilac,'Helvetica-Bold')
        text(618,54,book['edition'],11,'#D6D4EE',right=True)
        text(40,135,title,63,'#FFFFFF','Helvetica-Bold')
        shot(hero,166,360)
        text(44,538,caption,11,'#D6D4EE')
        text(616,538,'Metal     2048 x 1152     '+('2048' if side==0 else '1024')+' spp',11,lilac,right=True)
        text(44,581,label.upper(),12,lilac,'Helvetica-Bold')
        right = 616
        for target,heading,_,_,_ in reversed(pages):
            if target==key:
                continue
            linkText = ('Rendering' if target=='home' else heading)+'  >'
            text(right,581,linkText,12,'#DAD3FF','Helvetica-Bold',True)
            width = c.stringWidth(linkText,'Helvetica-Bold',12)
            link(target,right-width-5,560,width+10,30)
            right -= width+26
        start,stop=limits[side:side+2]
        rows=(stop-start+1)//2
        spacing = 13 if rows>19 else 14 if rows>17 else 15 if rows>16 else 16 if rows>15 else 17 if rows>14 else 18 if rows>13 else 19 if rows>12 else 21 if rows>11 else 23 if rows>10 else 25 if rows>9 else 29 if rows>8 else 33 if rows>7 else 37
        for j,a in enumerate(book['chapters'][start:stop]):
            contents[a["id"]]=key
            x,top=44+295*(j//rows),607+spacing*(j%rows)
            baseline=top+spacing/2+4
            box(x,top,271,.6,'#444351')
            text(x,baseline,f'{j+1+start:02}',11,lilac,'Helvetica-Bold')
            assert c.stringWidth(a['title'],'Helvetica-Bold',13)<243
            text(x+29,baseline,a['title'],13,'#FAF9FF','Helvetica-Bold')
            link(a['id'],x,top+1,270,spacing-1)
        text(44,888,'moterenderer.com/guide',12,lilac)
        c.linkURL(SITE,(44,29,220,50))
        text(616,888,'Select a topic to open it',11,'#CBC8DE',right=True)
        c.showPage()

    def reference(a):
        y=para(44,119,572,a['intro'],14,20,grey)+14
        for kind,value in a['blocks']:
            if kind=='heading':
                text(44,y+19,value,17,accent,'Helvetica-Bold')
                y+=31
            elif kind=='code':
                lines=value.splitlines()
                box(44,y,572,26+len(lines)*17,'#1C1C28',6)
                for k,line in enumerate(lines):
                    assert c.stringWidth(line,'Courier',11.25)<544,line
                    text(58,y+23+k*17,line,11.25,'#F4F2FF','Courier')
                y+=41+len(lines)*17
            else:
                y=para(44,y,572,value,13.5,19)+11
        if y>771: raise ValueError((a['id'],y))
        box(44,775,572,84,'#F0EEFB',7)
        box(44,775,4,84,accent,2)
        if para(61,789,538,a['tip'],12.5,17,ink)>851: raise ValueError(a['id'])

    for i,a in enumerate(book['chapters'],1):
        c.bookmarkPage(a['id'])
        c.addOutlineEntry(a['title'],a['id'])
        box(0,0,W,6,accent)
        text(44,45,'MOTE    /    USER GUIDE',11,accent,'Helvetica-Bold')
        text(616,45,f'{i:02}    /    '+a['group'].upper(),11,grey,'Helvetica-Bold',True)
        text(43,99,a['title'],31,ink,'Helvetica-Bold')
        assert c.stringWidth(a['title'],'Helvetica-Bold',31)<=572
        if 'blocks' in a:
            reference(a)
        else:
            assert para(44,115,570,a['intro'],14,19,grey)<=161
            box(44,173,572,362,'#191920',6)
            shot(a['shot'],173,362)
            assert para(44,544,572,a['caption'],10.7,14,grey)<576
            y=586
            for j,s in enumerate(a['steps'],1):
                box(44,y,22,22,'#EEEAFD',11)
                text(51.5,y+15,str(j),12,accent,'Helvetica-Bold')
                y=para(78,y+1,536,s)+13
            if y>788: raise ValueError((a['id'],y))
            box(44,790,572,67,'#F0EEFB',7)
            box(44,790,4,67,accent,2)
            if para(61,801,539,a['tip'],12.5,16,ink)>854: raise ValueError(a['id'])
        text(44,893,'<  Contents',11,accent,'Helvetica-Bold')
        link(contents[a['id']],42,877,110,23)
        text(263,893,'Open this topic online',11,accent)
        c.linkURL(SITE+'#'+a['id'],(260,25,394,45))
        text(616,893,f'{i+len(pages)}    /    {len(book["chapters"])+len(pages)}',11,grey,right=True)
        c.showPage()
    c.save()


def fingerprints():
    inputs=[GUIDE,Path(__file__).resolve(),OUTPUT,ROOT/'fixtures/Drift-Review.json',ROOT/'tools/mcp_config.py',
            ROOT/'tools/mote_mcp.py',ROOT/'mcp/Mote-Examples.mcpb',ROOT/'mcp/Mote-Scene.mcpb']
    return {str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest() for f in inputs}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true',help='Validate the authoring format without PDF tools')
    args=parser.parse_args()
    book=chapters()
    if args.check:
        if not LOCK.is_file() or json.loads(LOCK.read_bytes())!=fingerprints():
            raise SystemExit('Guide or agent files changed. Review docs/USER_GUIDE.md and rebuild with make guide.')
        print('Guide source PASS',len(book['chapters']))
        return
    import shutil
    BUILD.mkdir(parents=True,exist_ok=True)
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        folder=Path(tmp)
        render(book,folder)
        shutil.copyfile(ROOT/'fixtures/Drift-Review.json',folder/'Drift-Review.json')
        book['sha256']={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(folder.iterdir())}
        (folder/'guide.json').write_text(json.dumps(book,ensure_ascii=False,indent=2)+'\n')
        for f in folder.iterdir():
            f.replace(BUILD/f.name)
        shutil.copyfile(BUILD/OUTPUT.name,OUTPUT)
    LOCK.write_text(json.dumps(fingerprints(),indent=2)+'\n')
    print(OUTPUT)


if __name__=='__main__':
    main()
