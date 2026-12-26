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
SITE = 'https://moterenderer.com/guide/'
SHOTS = {'Atelier','Import','Selection','OrbitHistory','FreeHair','SavePreset','Presets',
         'Motion','Progress','Compare','Timings','Plume','Tresses'}


def chapters():
    header, *sections = GUIDE.read_text().strip().split('\n## ')
    entries = []
    for section in sections:
        title, tag, *body = [s.strip() for s in section.strip().splitlines() if s.strip()]
        key, group, shot, caption = re.fullmatch(r'<!-- (.+) -->',tag).group(1).split(' | ')
        assert re.fullmatch('[a-z-]+',key) and all(x['id'] != key for x in entries)
        assert shot in SHOTS and len(body)==5 and body[-1].startswith('> ')
        assert all(body[i].startswith(f'{i}. ') for i in range(1,4))
        assert all(line.count('**')%2==0 for line in body)
        entries.append(dict(id=key,group=group,title=title,shot=shot,caption=caption,
                            intro=body[0],steps=[s[3:] for s in body[1:4]],tip=body[-1][2:]))
    assert {item['shot'] for item in entries}==SHOTS
    return dict(edition=header.strip().splitlines()[-1],chapters=entries)


def render(book,folder):
    from PIL import Image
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
        p = Paragraph(html,ParagraphStyle('body',fontName='Helvetica',fontSize=size,
                                         leading=lead,textColor=HexColor(color)))
        _,h=p.wrap(width,H)
        p.drawOn(c,x,H-y-h)
        return y+h
    def link(name,x,y,w,h):
        c.linkRect('',name,(x,H-y-h,x+w,H-y),relative=0,thickness=0)
    def shot(key,y,maxh):
        raw=ROOT/'build/app-captures'/f'{key}.png'
        subprocess.run(['cwebp','-quiet','-q','91','-m','4','-sharp_yuv',str(raw),
                        '-o',str(folder/f'{key}.webp')],check=True)
        with Image.open(raw) as image:
            w,h=image.size
            scale=min(572/w,maxh/h)
            buf=BytesIO()
            image.convert('RGB').save(buf,'JPEG',subsampling=0,quality=90,optimize=True)
            c.drawImage(ImageReader(buf),(W-w*scale)/2,H-y-h*scale,w*scale,h*scale)
    c.bookmarkPage('home')
    c.addOutlineEntry('Contents','home')
    box(0,0,W,H,'#111119')
    text(42,54,'M O T E     /     R E N D E R E R',12,lilac,'Helvetica-Bold')
    text(618,54,book['edition'],11,'#D6D4EE',right=True)
    text(40,135,'User Guide',63,'#FFFFFF','Helvetica-Bold')
    shot('Atelier',171,365)
    text(44,581,'CONTENTS',12,lilac,'Helvetica-Bold')
    text(616,581,'Select a topic to jump to it',11,'#CBC8DE',right=True)
    assert len(book['chapters'])<=14
    for i,a in enumerate(book['chapters']):
        x,y=44+295*(i//7),612+37*(i%7)
        box(x,y-11,271,.6,'#444351')
        text(x,y+11,f'{i+1:02}',11,lilac,'Helvetica-Bold')
        text(x+29,y+11,a['title'],13,'#FAF9FF','Helvetica-Bold')
        link(a['id'],x,y-10,270,34)
    text(44,888,'moterenderer.com/guide',12,lilac)
    c.linkURL(SITE,(44,29,220,50))
    c.showPage()
    for i,a in enumerate(book['chapters'],1):
        c.bookmarkPage(a['id'])
        c.addOutlineEntry(a['title'],a['id'])
        box(0,0,W,6,accent)
        text(44,45,'MOTE    /    USER GUIDE',11,accent,'Helvetica-Bold')
        text(616,45,f'{i:02}    /    '+a['group'].upper(),11,grey,'Helvetica-Bold',True)
        text(43,99,a['title'],31,ink,'Helvetica-Bold')
        assert c.stringWidth(a['title'],'Helvetica-Bold',31)<=572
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
        link('home',42,877,110,23)
        text(263,893,'Open this topic online',11,accent)
        c.linkURL(SITE+'#'+a['id'],(260,25,394,45))
        text(616,893,f'{i+1}    /    {len(book["chapters"])+1}',11,grey,right=True)
        c.showPage()
    c.save()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true',help='Validate the authoring format without PDF tools')
    args=parser.parse_args()
    book=chapters()
    if args.check:
        if OUTPUT.exists():
            index=json.loads((BUILD/'guide.json').read_text())
            hashes=index.pop('sha256')
            assert book==index,'Guide content changed. Rebuild with make guide.'
            assert hashlib.sha256(OUTPUT.read_bytes()).hexdigest()==hashes[OUTPUT.name]
            for name,digest in hashes.items():
                assert hashlib.sha256((BUILD/name).read_bytes()).hexdigest()==digest, name
        print('Guide source PASS',len(book['chapters']))
        return
    import shutil
    BUILD.mkdir(parents=True,exist_ok=True)
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        folder=Path(tmp)
        render(book,folder)
        book['sha256']={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(folder.iterdir())}
        (folder/'guide.json').write_text(json.dumps(book,ensure_ascii=False,indent=2)+'\n')
        for f in folder.iterdir():
            f.replace(BUILD/f.name)
        shutil.copyfile(BUILD/OUTPUT.name,OUTPUT)
    print(OUTPUT)


if __name__=='__main__':
    main()
