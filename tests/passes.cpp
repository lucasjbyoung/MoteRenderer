// Verify actual Blender multipart storage independently of the Python adapter.
#include <ImfMultiPartInputFile.h>
#include <ImfInputPart.h>
#include <ImfInputFile.h>
#include <ImfFrameBuffer.h>
#include <ImfHeader.h>
#include <ImfChannelList.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <vector>

constexpr int width=160,height=120;
using Film=std::vector<float>;
using Path=std::filesystem::path;
struct Sample { float z,nx,ny,nz; unsigned instance,material,primitive,light; };
static_assert(sizeof(Sample)==32);

template<class Input>
static Film readChannel(Input &file,const std::string &name) {
    auto window=file.header().dataWindow();
    auto channel=file.header().channels().findChannel(name);
    if (!channel || channel->type!=Imf::FLOAT || window.min.x || window.min.y ||
        window.max.x!=width-1 || window.max.y!=height-1)
        throw std::runtime_error("Unexpected channel or window for "+name);
    Film values(width*height);
    Imf::FrameBuffer fb;
    fb.insert(name,Imf::Slice(Imf::FLOAT,(char*)values.data(),sizeof(float),width*sizeof(float)));
    file.setFrameBuffer(fb);
    file.readPixels(0,height-1);
    return values;
}

int main(int argc,char **argv) { try {
    if (argc!=2) return 2;
    Path root=argv[1];
    Imf::MultiPartInputFile file((root/"passes.exr").c_str());
    Imf::InputFile final((root/"final.exr").c_str());
    auto read=[&](const std::string &layer,const std::string &component) {
        std::string id="ViewLayer."+layer;
        for (int i=0;i<file.parts();i++) {
            if (file.header(i).name()!=id) continue;
            Imf::InputPart part(file,i);
            return readChannel(part,id+"."+component);
        }
        throw std::runtime_error("Missing Blender layer "+id);
    };
    for (auto c:{"R","G","B","A"})
        if (read("Combined",c)!=readChannel(final,c)) throw std::runtime_error("Changed beauty");
    std::vector<Sample> raw(width*height);
    std::ifstream source(root/"reference/frame.geom",std::ios::binary);
    if (!source.read((char*)raw.data(),raw.size()*sizeof(Sample)) || source.peek()!=EOF)
        throw std::runtime_error("Geometry reference size");
    Film channels[]={read("Mote Depth","Z"),read("Mote Normal","X"),read("Mote Normal","Y"),
                     read("Mote Normal","Z"),read("Mote Instance","X"),read("Mote Material","X"),
                     read("Mote Primitive","X"),read("Mote Light","X")};
    float worst[8]={};
    for (size_t i=0;i<raw.size();i++) {
        auto p=raw[i];
        float expected[]={p.z,p.nx,-p.nz,p.ny,float(p.instance),float(p.material),float(p.primitive),float(p.light)};
        for (int c=0;c<8;++c) {
            if (!std::isfinite(channels[c][i])) throw std::runtime_error("Nonfinite pass");
            worst[c]=std::max(worst[c],std::abs(channels[c][i]-expected[c]));
        }
    }
    printf("Blender multipart vs native max absolute Z, XYZ and four IDs");
    for (float error:worst) printf(" %.8g",error);
    puts("");
    for (int c=0;c<8;c++)
        if (worst[c]>(c==0?1.e-4f:c<4?1.e-5f:0.f)) throw std::runtime_error("Geometry channel mismatch");
    struct Stats { unsigned count; float mean,variance,error; };
    std::vector<Stats> stats(width*height);
    std::ifstream in(root/"reference/frame.stats",std::ios::binary);
    if (!in.read((char*)stats.data(),stats.size()*sizeof(Stats)) || in.peek()!=EOF)
        throw std::runtime_error("Sampling reference size");
    Film moments[]={read("Mote Samples","X"),read("Mote Luminance","X"),
                    read("Mote Variance","X"),read("Mote Std Error","X")};
    float worstMoment[4]={};
    for (size_t i=0;i<stats.size();++i) {
        auto s=stats[i];
        float expected[]={float(s.count),s.mean,s.variance,s.error};
        for (int c=0;c<4;++c) {
            if (!std::isfinite(moments[c][i])) throw std::runtime_error("Nonfinite sampling pass");
            worstMoment[c]=std::max(worstMoment[c],std::abs(moments[c][i]-expected[c]));
        }
    }
    printf("Blender multipart max absolute count, mean, variance and error");
    for (float e:worstMoment) printf(" %.8g",e);
    puts("");
    for (int c=0;c<4;++c)
        if (worstMoment[c]>(c==0?0.f:1.e-5f)) throw std::runtime_error("Sampling channel mismatch");
    puts("Blender Combined identical, normals in Blender axes and integer IDs PASS");
    return 0;
} catch (const std::exception &e) { fprintf(stderr,"%s\n",e.what()); return 1; } }
