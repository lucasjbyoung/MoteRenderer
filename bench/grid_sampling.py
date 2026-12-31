"""Between-seed noise and Metal beauty-command time for additive grid pairs."""
import argparse
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import tempfile

import numpy as np

ROOT=Path(__file__).resolve().parents[1]


def scene(test):
    a=dict(center=[0]*3,size=[3,2,1],extinction=.35,g=.45,albedo=.55,scattering=[.3,.12,0],absorption=[.1,0,.7],
           density=dict(profile='custom',resolution=[1,1,4],values=[0,2,.25,1]))
    b=dict(center=[0]*3,size=[.75,2,3],extinction=0,g=-.25,albedo=0,scattering=[0,.2,.4],absorption=[0,.4,.6],
           density=dict(profile='custom',resolution=[4,1,1],values=[.5,0,1.5,.125]),rotation=[0,90,0])
    sun=dict(kind='sun',direction=[0,0,1],irradiance=[4*math.pi]*3)
    f=1e-5
    if test!='slab':
        f=.45
        a.update(density=dict(profile="wisps",storage="sparse",scale=3))
        b.update(density=dict(profile="billows",scale=2),rotation=[0,85,15])
        if test=='grey':
            for m in [a,b]:
                m.update(g=.35,extinction=.85,albedo=.8,scattering=[0]*3,absorption=[0]*3)
        if test=='opposed':
            a['g']=.75
            b['g']=-.55
        if test=='disk':
            sun.update(angle=.35)
    return dict(version=1,width=96,height=64,camera=dict(eye=[0,0,2],forward=[0,0,-1],right=[f,0,0],up=[0,.666*f,0]),
                meshes=[dict(primitive='sphere')],materials=[dict(kind='diffuse',color=[.5]*3)],
                instances=[dict(mesh=0,material=0,mask=0)],medium=dict(a,second=b,overlap='add'),light=sun)


def run(cli,source,out,depth,spp,seed):
    proc=subprocess.run([cli,'render',source,'--spp',str(spp),'--seed',str(seed),'--backend','metal',
        '--format','raw','--depth',str(depth),'--roulette','5','--aovs','none','--output',out],check=True,stdout=subprocess.PIPE)
    assert b'Metal two grids' in proc.stdout
    img=np.fromfile(out/'frame.rgba',np.float32).reshape(-1,4)[:,:3].astype(float)
    assert np.isfinite(img).all() and img.mean()>0
    info=json.loads((out/'result.json').read_text())
    return img,info['performance']['metal']['beauty_ms']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before",type=Path,help="Optional earlier two-grid CLI with matching shaders")
    parser.add_argument("--match-ms",type=float,help="Calibrate spp per worker to a target Metal beauty time")
    args=parser.parse_args()
    if args.match_ms is not None and not 1<=args.match_ms<=1000:
        parser.error("Choose a GPU budget from 1 to 1000 ms")
    workers={"before":args.before} if args.before else {}
    workers["current"]=ROOT/"build/mote-render"
    choices=list(workers)
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
        folder=Path(tmp)
        source=folder/'probe.mote'
        for test in ['slab','grey','colour','opposed','disk']:
            depth=1 if test=='slab' else 4
            source.write_text(json.dumps(scene(test)))
            stats={key:[] for key in choices}
            draws={key:[] for key in choices}
            spp=256 if test=='slab' else 64
            counts=dict.fromkeys(choices,spp)
            if args.match_ms:
                # Use separate calibration seeds. Never tune counts on measured films.
                costs={key:[] for key in choices}
                for i in range(4):
                    for name in choices[::1 if i%2 else -1]:
                        _,ms=run(workers[name],source,folder/f"{test}-pilot-{name}-{i}",depth,counts[name],7011+i)
                        if i:
                            costs[name].append(ms/counts[name])
                        slope=median(costs[name]) if i else ms/counts[name]
                        counts[name]=max(1,min(65536,round(args.match_ms/slope)))
                print(test,"target ms",args.match_ms,"calibrated spp",counts)
            for i in range(9):
                for name in (choices[i%len(choices):]+choices[:i%len(choices)]):
                    film,cost=run(workers[name],source,folder/f"{test}-{name}-{i}",depth,counts[name],101+137*i)
                    if i:
                        stats[name].append(cost)
                        draws[name].append(film)
                    elif test=='slab':
                        print(test,name,'warm mean',film.mean(axis=0))
            rates={}
            for name in choices:
                v=np.array(draws[name])
                noise=np.sqrt(v.var(axis=0,ddof=1).mean())
                t=median(stats[name])
                rates[name]=noise*math.sqrt(t)
                # RMS at equal time assumes variance scales inversely with GPU time.
                print(test,name,'GPU %.2f ms RGB RMS %.6f normalised to same GPU time %.4f'%(t,noise,rates[name]/rates[choices[0]]),'mean',v.mean(axis=(0,1)))


if __name__=="__main__":
    main()
