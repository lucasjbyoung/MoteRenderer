#include "../src/output.h"
int runUsd(int,char **);
void writeUsdFrame(const Frame &image,uint w,uint h,const char *base) {
    for (auto v:image) for (int c=0;c<3;c++) requireOutput(std::isfinite(v[c]) && v[c]>=0,"Bad film");
    save(image,w,h,base);
}
int main(int argc,char **argv) { @autoreleasepool {
    try { return runUsd(argc,argv); }
    catch (const std::exception &e) { fprintf(stderr,"%s\n",e.what()); return 1; }
}}
