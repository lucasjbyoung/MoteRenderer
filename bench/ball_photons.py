"""Forward photon reference for ball_focus.py, independent of Mote's ray tracer."""
import math
from statistics import fmean, stdev

import numpy as np

from ball_focus import LE, RADIUS, RHO, angular

RADII=np.array([.1,.05,.025,.0125,.00625])
BATCH=65536


def dot(a,b):
    return np.sum(a*b,axis=1)


def simulate(seed,ior,half,batches=8):
    # Explicitly sample two areas, the source and a square through the
    # centre of the ball. Every incoming ray meeting the sphere crosses
    # this square, including near-side hits. The square is only a proposal.
    size=.55
    # In either axial section, a ray through plane coordinate x
    # passes within R iff 4 x^2 <= R^2 (4 + (x - source)^2).
    span=4-RADIUS**2
    assert (2*RADIUS*math.sqrt(span+half**2)+half*RADIUS**2)/span<size
    rng=np.random.Generator(np.random.PCG64(seed))
    totals=np.zeros(3+len(RADII))
    for _ in range(batches):
        # Translate the centre to the origin. Receiver plane is z=-1.
        rays=rng.uniform(-1,1,(BATCH,4))
        origin=np.column_stack((rays[:,:2]*half,np.full(BATCH,2.)))
        target=np.column_stack((rays[:,2:]*size,np.zeros(BATCH)))
        d=target-origin
        length2=dot(d,d)
        d/=np.sqrt(length2)[:,None]
        near=-dot(d,origin)
        discr=near*near+RADIUS**2-dot(origin,origin)
        hit=discr>0
        # Flux accounts for projected solid angle and emitter cosine.
        power=LE*(2*half)**2*(2*size)**2*4/length2[hit]**2
        d=d[hit]
        entry=origin[hit]+(near[hit]-np.sqrt(discr[hit]))[:,None]*d
        normal=entry/RADIUS
        ci=-dot(normal,d)
        ct=np.sqrt(1-(1-ci**2)/ior**2)
        inside=d/ior+(ci/ior-ct)[:,None]*normal
        exit_normal=normal+2*ct[:,None]*inside
        outgoing=ior*inside+(ci-ior*ct)[:,None]*exit_normal
        assert np.max(abs(dot(outgoing,outgoing)-1))<1e-11
        rs=(ci-ior*ct)/(ci+ior*ct)
        rp=(ior*ci-ct)/(ior*ci+ct)
        transmitted=power*(1-.5*(rs*rs+rp*rp))**2
        down=outgoing[:,2]<0
        exit_point=RADIUS*exit_normal[down]
        direction=outgoing[down]
        t=(-1-exit_point[:,2])/direction[:,2]
        point=exit_point[:,:2]+t[:,None]*direction[:,:2]
        radius2=dot(point,point)
        received=transmitted[down]
        totals[:3]+=[np.sum(power),np.sum(transmitted),np.sum(received)]
        for i,r in enumerate(RADII):
            totals[3+i]+=np.sum(received[radius2<r*r])
    totals/=BATCH*batches
    assert np.all(totals[:-1]>=totals[1:]) and np.all(totals>0)
    return totals


def run(ior,half):
    # Project the solid angle of a sphere onto a differential emitter.
    # Integration over the source becomes the square's solid angle at
    # the ball centre times pi R^2. This tests the proposal independently.
    incoming=LE*math.pi*RADIUS**2*4*math.atan(half**2/(2*math.sqrt(4+2*half**2)))
    axial=angular(ior,half,262144)
    samples=np.array([simulate(seed,ior,half) for seed in range(42,50)])
    assert np.array_equal(samples[0],simulate(42,ior,half))
    estimates=np.mean(samples,axis=0)
    print(ior,half,"expected incident",incoming,"incident, transmitted, down",estimates[:3])
    assert abs(estimates[0]/incoming-1)<.002
    # Uniform disk estimate of reflected radiance from the diffuse plane.
    radiance=samples[:,3:]*RHO/(math.pi**2*RADII**2)
    print("radius, mean, signed relative difference from axial point, relative standard deviation")
    for radius,values in zip(RADII,radiance.T):
        print(radius,fmean(values),fmean(values)/axial-1,stdev(values)/axial)
    assert abs(fmean(radiance[:,-1])/axial-1)<.05


if __name__=="__main__":
    for index,width in ((1.33,.1),(1.5,.1),(1.5,.025)):
        run(index,width)
