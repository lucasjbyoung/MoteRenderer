#include <ImfInputFile.h>
#include <ImfFrameBuffer.h>
#include <ImfHeader.h>
#include <ImfChannelList.h>
#include <cmath>
#include <cstdio>
#include <vector>
#include <stdexcept>

static std::vector<float> readRGB(const char *path) {
    Imf::InputFile file(path);
    auto box=file.header().dataWindow();
    if (box.min.x || box.min.y || box.max.x!=159 || box.max.y!=119)
        throw std::runtime_error("Unmatched camera gate");
    std::vector<float> rgb(160*120*3);
    Imf::FrameBuffer fb;
    const char *names[]={"R","G","B"};
    for (int c=0;c<3;c++) {
        if (!file.header().channels().findChannel(names[c])) throw std::runtime_error("No RGB channel");
        fb.insert(names[c],Imf::Slice(Imf::FLOAT,(char*)(rgb.data()+c),3*sizeof(float),160*3*sizeof(float)));
    }
    file.setFrameBuffer(fb);
    file.readPixels(0,119);
    return rgb;
}
int main(int argc,char **argv) {
    if (argc!=1 && argc!=3) return 2;
    auto a=readRGB(argc==3?argv[1]:"build/usd.exr");
    auto b=readRGB(argc==3?argv[2]:"build/usdrecord.exr");
    double norm=0,diff=0;
    for (size_t i=0;i<a.size();i++) {
        const double value=a[i],delta=value-b[i];
        norm+=value*value;
        diff+=delta*delta;
    }
    double rel=std::sqrt(diff/norm);
    printf("CLI half vs usdrecord float RGB relative linear L2 %.8f\n",rel);
    return rel<.01?0:1;
}
