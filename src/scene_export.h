#pragma once
#include "scene.h"
#include "animation.h"
#include "render_options.h"
#include <arpa/inet.h>
#include <filesystem>
#include <set>
#include <sstream>
#include <zlib.h>

namespace mote::delivery {
namespace fs=std::filesystem;
using std::string;
struct Request {
    string format;
    fs::path folder;
    NSNumber *frame=nil;
    bool allow=false;

    explicit Request(string kind):format(std::move(kind)) {}
    Request(int argc,const char *const *argv,string kind):Request(std::move(kind)) {
        check(argc>=3,"Expected export-scene SHOT.mote");
        std::set<string> seen;
        for (int i=3;i<argc;++i) {
            string key=argv[i];
            check(seen.insert(key).second,"Duplicate export option");
            if (key=="--allow-lossy") {allow=true;continue;}
            check(++i<argc && *argv[i],"Missing export option value");
            if (key=="--format") format=argv[i];
            else if (key=="--output") folder=argv[i];
            else if (key=="--time") {
                char *end=nullptr;
                double value=std::strtod(argv[i],&end);
                check(end!=argv[i] && !*end && std::isfinite(value),"Invalid frame");
                frame=@(value);
            } else throw std::runtime_error("Unknown export option");
        }
    }
    NSDictionary *read(const char *path) const {
        auto file=fs::path(path);
        check(file.extension()==".mote" && fs::is_regular_file(file) && fs::file_size(file)<=snapshotBytes,
              "Expected a .mote file up to 256 MiB");
        NSData *bytes=[NSData dataWithContentsOfFile:[NSString stringWithUTF8String:path]];
        check(bytes && bytes.length<=snapshotBytes,"Cannot read input scene");
        NSDictionary *doc=[NSJSONSerialization JSONObjectWithData:bytes options:0 error:nullptr];
        check([doc isKindOfClass:NSDictionary.class],"Invalid .mote document");
        return doc;
    }
    Snapshot evaluate(NSDictionary *doc) {
        Snapshot scene;
        if (doc[@"animation"]) {
            shot::Clip clip(doc);
            if (!frame) frame=@(clip.time);
            scene=clip.pose(frame.doubleValue);
        } else {
            check(!frame,"--time requires an animated scene");
            scene=decodeSnapshot(doc);
        }
        NSDictionary *defaults=controls()[@"render"];
        configureRender(scene,@{@"depth":defaults[@"depth"][@"default"],@"roulette":defaults[@"roulette"][@"default"]});
        return scene;
    }
};

template<class F> void stage(const fs::path &folder,F writeAndVerify) {
    auto dest=fs::absolute(folder);
    check(!dest.filename().empty() && dest.filename()!="." && dest.filename()!=".." &&
          fs::is_directory(dest.parent_path()) && !fs::exists(fs::symlink_status(dest)),
          "Choose a new export folder in an existing directory");
    string temp=(dest.parent_path()/".mote-export-XXXXXX").string();
    check(mkdtemp(temp.data())!=nullptr,"Cannot stage the export in this directory");
    struct Cleanup {
        fs::path dir;
        ~Cleanup() { if (!dir.empty()) {std::error_code ec; fs::remove_all(dir,ec);} }
    } cleanup{temp};
    writeAndVerify(fs::path(temp));
    check(renamex_np(temp.c_str(),dest.c_str(),RENAME_EXCL)==0,"Cannot publish export. Choose a new folder.");
    cleanup.dir.clear();
}

inline NSArray *strings(const std::set<string> &items) {
    auto result=[NSMutableArray array];
    for (auto &s:items) [result addObject:[NSString stringWithUTF8String:s.c_str()]];
    return result;
}

// PNG rows start at the top, the atlas at the bottom. Convert the selected
// channels before quantisation, including linear to sRGB for colour maps.
template<class Atlas,class Sample>
string png(const Atlas &atlas,const TextureInfo &im,bool srgb,bool encode,
           std::set<string> &losses,Sample sample) {
    auto start=atlas.offsets.at(im.start);
    std::vector<uint8_t> raw;
    bool rounded=false;
    for (uint row=im.height;row>0;--row) {
        raw.push_back(0);
        for (uint x=0;x<im.width;++x) {
            auto p=sample(atlas.pixels.at(start+(row-1)*im.width+x));
            for (int c=0;c<3;++c) {
                float v=p[c];
                if (srgb) v=v<=.0031308f?12.92f*v:1.055f*std::pow(v,1/2.4f)-.055f;
                auto b=uint8_t(std::lround(255*std::clamp(v,0.f,1.f)));
                raw.push_back(b);
                float decoded=srgb?decodeSrgb(b/255.f):b/255.f;
                rounded|=std::abs(decoded-p[c])>1.e-6f;
            }
        }
    }
    if (rounded) losses.insert("Texture samples are rounded to 8-bit PNG.");
    if (!encode) return {};
    std::ostringstream out;
    out.write("\x89PNG\r\n\x1a\n",8);
    auto word=[&](uint n){ uint be=htonl(n);out.write((const char *)&be,4); };
    auto chunk=[&](const char *type,const uint8_t *data,size_t size) {
        word(uint(size));out.write(type,4);
        auto crc=crc32(0,(const Bytef *)type,4);
        if (size) {out.write((const char *)data,size);crc=crc32(crc,data,uInt(size));}
        word(uint(crc));
    };
    uint header[]={htonl(im.width),htonl(im.height),htonl(0x08020000),0};
    chunk("IHDR",(const uint8_t *)header,13);
    uLongf size=compressBound(raw.size());
    std::vector<uint8_t> compressed(size);
    check(compress(compressed.data(),&size,raw.data(),raw.size())==Z_OK,"Cannot compress texture");
    chunk("IDAT",compressed.data(),size);
    chunk("IEND",nullptr,0);
    check(bool(out),"Cannot encode export texture");
    return out.str();
}
}
