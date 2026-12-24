"""Double precision references from the primary chromaticities in CSS Color 4."""
from math import fsum

REC709=((.64,.33),(.30,.60),(.15,.06))
DISPLAY_P3=((.68,.32),(.265,.69),(.15,.06))
REC2020=((.708,.292),(.170,.797),(.131,.046))


def xyz(x,y):
    return x/y,1.,(1-x-y)/y


def weights(columns,target):
    # Solve for the three primary intensities producing target XYZ.
    def volume(a,b,c):
        return fsum(a[i]*(b[(i+1)%3]*c[(i+2)%3]-b[(i+2)%3]*c[(i+1)%3]) for i in range(3))
    total=volume(*columns)
    return [volume(*[target if j==i else v for j,v in enumerate(columns)])/total for i in range(3)]


def primaries(xy):
    cols=[xyz(x,y) for x,y in xy]
    intensity=weights(cols,xyz(.3127,.3290))
    return [[v*s for v in col] for col,s in zip(cols,intensity)]


def linear(rgb,source,encoded=False):
    if encoded:
        rgb=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in rgb]
    tristimulus=[fsum(c[i]*x for c,x in zip(primaries(source),rgb)) for i in range(3)]
    return weights(primaries(REC709),tristimulus)
