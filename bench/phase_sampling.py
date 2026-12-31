"""Single collision, coaxial cap with unit radiance and one draw per MIS technique."""
import itertools
import math
from statistics import median

import numpy as np

NODES,WEIGHTS=np.polynomial.legendre.leggauss(128)


def cap(c,g):
    if g==0:
        return .5*(1-c)
    return (1-g*g)/(2*g)*(1/(1-g)-1/math.sqrt(1+g*g-2*g*c))


def compare(gs,weights,angle):
    c0=math.cos(math.radians(angle))
    c=(1+c0+(1-c0)*NODES)/2
    dw=WEIGHTS*(math.pi*(1-c0))
    light=1/(2*math.pi*(1-c0))
    phases=np.stack([(1-g*g)/(4*math.pi*(1+g*g-2*g*c)**1.5) for g in gs])
    p=min(.9375,max(.0625,weights[0].sum()/weights.sum()))
    probabilities=np.array([p,1-p])
    truth=weights.T@np.array([cap(c0,g) for g in gs])

    def moments(kernel,pdf):
        # Outside the cap the continuation is zero. The direct sample and
        # continuation are independent given the proposal, hence 2 E[X] E[Y].
        den=pdf*pdf+light**2
        direct=kernel*light/den
        cont=kernel*pdf/den
        a=direct@(dw*light)
        b=cont@(dw*pdf)
        return np.stack([a+b,(direct**2)@(dw*light)+(cont**2)@(dw*pdf)+2*a*b])

    def rms(m):
        np.testing.assert_allclose(m[0],truth,atol=2e-10,rtol=0)
        return math.sqrt((m[1]-truth**2).sum()/(truth@truth))

    conditional=sum(prob*moments(phase*coef[:,None]/prob,phase)
                    for prob,phase,coef in zip(probabilities,phases,weights))
    full=moments(weights.T@phases,probabilities@phases)
    return rms(conditional),rms(full)


if __name__=="__main__":
    cases=[]
    for a,b in itertools.product([-.85,-.4,0,.4,.85],repeat=2):
        for ratio in [.01,.10,.30,.50,.90,.99]:
            for angle in [10,30,60,90,120]:
                old,new=compare((a,b),np.array([[ratio]*3,[1-ratio]*3]),angle)
                cases.append((new/old,a,b,ratio,angle))
    print(len(cases),"comparisons, increases above 1%",sum(c[0]>1.01 for c in cases))
    print("median RMS ratio",median(c[0] for c in cases))
    print("worst ratio, g1, g2, fraction 1, degrees",*max(cases))
    for angle in [15,45,90]:
        a,b=compare((.5,-.15),np.array([[.7,.4,.1],[.1,.4,.7]]),angle)
        print("warm and cool",angle,"RMS ratio",b/a)
