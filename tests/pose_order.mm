// The two additive grids can produce equal films even with the wrong slot order.
// Test the actual post-interpolation tie break independently of shader rounding.
#import <Foundation/Foundation.h>
#include "../src/animation.h"

int main() {
    @autoreleasepool {
        NSDictionary *track=@{@"keys":@[@{@"time":@0},@{@"time":@2,@"weight":@0}]};
        NSDictionary *box=@{@"center":@[@0,@0,@0],@"size":@[@1,@1,@1],
                            @"density":@{@"profile":@"custom",@"resolution":@[@1,@1,@1],@"values":@[@1]}};
        NSMutableDictionary *pair=[box mutableCopy];
        pair[@"second"]=box;
        mote::shot::Clip clip(@{@"instances":@[],@"medium":pair,@"animation":@{
            @"start":@0,@"end":@2,@"tracks":@[],@"density_pair":@{@"second":track}}});
        mote::Snapshot s;
        s.density={1};
        s.secondField.density={1};
        s.orderByDensity=true;
        for (int t:{0,1,2,0}) {
            s=clip.retime(s,t);
            if (s.density[0]!=1 || s.secondField.density[0]!=1-.5f*t || s.secondFirst!=(t!=0)) {
                fprintf(stderr,"Wrong density order at frame %d\n",t);
                return 1;
            }
        }
        puts("Coincident fog slot order, interpolation and return to tie PASS");
    }
}
