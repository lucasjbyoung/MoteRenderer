#pragma once
#include "translate.h"
#include <pxr/usd/sdf/layerUtils.h>
#include <pxr/usd/sdf/assetPath.h>
#include <pxr/base/vt/dictionary.h>
#include <filesystem>
#include <fstream>
#include <set>
#include <zlib.h>

// Only the isolated reader and the USD-enabled CLI use this path. The renderer
// receives the usual snapshot. Never expand member paths on the host filesystem.
namespace mote::package {
namespace fs=std::filesystem;
using namespace pxr;
constexpr size_t MiB=1024*1024;

inline std::string folded(std::string text) {
    for (auto &c:text) if (c>='A' && c<='Z') c+='a'-'A';
    return text;
}
inline bool layerName(const std::string &name) {
    auto ext=folded(fs::path(name).extension().string());
    return ext==".usda" || ext==".usdc" || ext==".usd";
}
inline void pathSyntax(const std::string &path) {
    check(!path.empty() && path.size()<=1024 && path[0]!='/' &&
          path.find_first_of("\\:[]?#%$`<>") == std::string::npos &&
          path.find("//")==std::string::npos,"Expected a relative USDZ member path");
    for (unsigned char c:path) check(c>=32 && c!=127,"Invalid USDZ path character");
}

// The two ZIP directories must describe exactly the same ordered, contiguous
// members. Reject descriptors, encryption, compression, ZIP64 and ambiguous
// names before giving the archive to OpenUSD.
class Archive {
    std::vector<char> bytes;
    uint32_t field(size_t pos,size_t width=4) const {
        check(pos<=bytes.size() && width<=bytes.size()-pos,"Truncated USDZ directory");
        uint32_t value=0;
        for (size_t i=0;i<width;++i) value|=uint32_t(uint8_t(bytes[pos+i]))<<(8*i);
        return value;
    }
    uint32_t small(size_t pos) const { return field(pos,2); }
public:
    std::map<std::string,std::string_view> members;
    std::string first;
    explicit Archive(const fs::path &source) {
        check(fs::is_regular_file(source),"Expected a regular USDZ file");
        auto size=fs::file_size(source);
        check(size>=22 && size<=128*MiB,"Expected a USDZ package up to 128 MiB");
        bytes.resize(size);
        std::ifstream input(source,std::ios::binary);
        check(input.read(bytes.data(),size) && input.peek()==EOF && !input.bad(),"Cannot read USDZ");
        const size_t end=size-22;
        check(field(end)==0x06054b50 && field(end+4)==0 && !small(end+20),"Invalid USDZ end record");
        size_t count=small(end+10),directory=field(end+16);
        check(count && count<=512 && small(end+8)==count && directory+field(end+12)==end,
              "Expected a USDZ package with 1 to 512 entries");
        std::set<std::string> unique;
        size_t local=0,central=directory,layers=0;
        for (size_t i=0;i<count;++i) {
            check(central+46<=end && field(central)==0x02014b50 && field(central+42)==local &&
                  local+30<=directory && field(local)==0x04034b50,"Inconsistent USDZ directory");
            size_t length=small(local+26),start=local+30+length+small(local+28);
            size_t next=central+46+small(central+28)+small(central+30)+small(central+32);
            size_t n=field(local+18);
            check(length && length<=1024 && small(central+28)==length && next<=end &&
                  start%64==0 && n && start+n<=directory,"Invalid USDZ member size or alignment");
            check((small(local+6)&~0x800u)==0 && !small(local+8) && !small(central+34) &&
                  field(local+22)==n && field(central+20)==n && field(central+24)==n &&
                  field(central+8)==field(local+6),"USDZ requires uncompressed, unencrypted members");
            auto mode=(field(central+38)>>16)&0170000;
            check((!mode || mode==0100000) && !(field(central+38)&16),"Expected regular USDZ members");
            auto crc=field(local+14);
            check(field(central+16)==crc && crc32(0,reinterpret_cast<const Bytef *>(bytes.data()+start),n)==crc,
                  "USDZ member checksum mismatch");
            std::string name(bytes.data()+local+30,length);
            pathSyntax(name);
            check(name.back()!='/' && fs::path(name).lexically_normal().string()==name &&
                  name!=".." && name.rfind("../",0)!=0 && unique.insert(folded(name)).second &&
                  name.compare(0,length,bytes.data()+central+46,length)==0,"Invalid or duplicate USDZ member");
            if (!i) {
                check(layerName(name),"Put the USD root layer first in the package");
                first=name;
            }
            if (layerName(name)) check(++layers<=64,"Too many USDZ layers");
            else {
                auto ext=folded(fs::path(name).extension().string());
                check((ext==".png" || ext==".jpg" || ext==".jpeg") && n<=32*MiB,
                      "USDZ supports USD layers and PNG or JPEG images up to 32 MiB each");
            }
            members.emplace(name,std::string_view(bytes.data()+start,n));
            local=start+n;
            central=next;
        }
        check(local==directory && central==end,"Unexpected data between USDZ members");
        for (auto &path:unique)
            for (size_t i=path.find('/');i!=std::string::npos;i=path.find('/',i+1))
                check(!unique.count(path.substr(0,i)),"Conflicting USDZ member names");
    }
    void save(const fs::path &path) const {
        std::ofstream out(path,std::ios::binary);
        out.write(bytes.data(),bytes.size());
        out.close();
        check(bool(out),"Cannot stage USDZ package");
    }
};

// A private copy binds validation, layer composition and texture reads to the
// same bytes. A changed source or an unrelated loose sibling cannot supply data.
struct Scratch {
    std::string folder;
    Scratch() {
        auto name=(fs::temp_directory_path()/"mote-usdz-XXXXXX").string();
        check(mkdtemp(name.data()),"Cannot stage USDZ");
        folder=std::move(name);
    }
    ~Scratch() { std::error_code ec; fs::remove_all(folder,ec); }
};

struct Package {
    Archive archive;
    Scratch scratch;
    std::string prefix;
    std::map<std::string,SdfLayerRefPtr> layers;
    PackageImages images;

    void requireMember(const std::string &owner,const std::string &path,bool composition=false) const {
        if (path.empty()) return; // Internal reference or empty texture slot.
        pathSyntax(path);
        auto target=(fs::path(owner).parent_path()/path).lexically_normal().string();
        check(archive.members.count(target) && (!composition || layerName(target)),
              "Missing or escaping USDZ dependency. Include all layers and textures in the package.");
        auto resolved=SdfComputeAssetPathRelativeToLayer(layers.at(owner),path);
        check(resolved==prefix+target+"]","USDZ dependency must resolve within its package");
    }
    void assets(const std::string &owner,const VtValue &value,unsigned depth=0) const {
        check(depth<=32,"Excessive USDZ metadata nesting");
        if (value.IsHolding<SdfAssetPath>())
            requireMember(owner,value.UncheckedGet<SdfAssetPath>().GetAuthoredPath());
        else if (value.IsHolding<VtArray<SdfAssetPath>>())
            for (auto &asset:value.UncheckedGet<VtArray<SdfAssetPath>>()) requireMember(owner,asset.GetAuthoredPath());
        else if (value.IsHolding<VtDictionary>())
            for (auto &entry:value.UncheckedGet<VtDictionary>()) assets(owner,entry.second,depth+1);
        else if (value.IsHolding<SdfTimeSampleMap>())
            for (auto &entry:value.UncheckedGet<SdfTimeSampleMap>()) assets(owner,entry.second,depth+1);
    }
    explicit Package(const fs::path &source):archive(source) {
        auto file=fs::canonical(scratch.folder)/"scene.usdz";
        archive.save(file);
        prefix=file.string()+"[";
        for (auto &[name,bytes]:archive.members) {
            auto identifier=prefix+name+"]";
            if (!layerName(name)) { images.emplace(identifier,bytes); continue; }
            auto layer=SdfLayer::FindOrOpen(identifier);
            check(layer && layer->GetRealPath()==identifier,"Unreadable USDZ layer");
            layers.emplace(name,layer);
        }
        // Sdf reads individual layers without composing them. Check all layers,
        // including inactive variants, before UsdStage can follow dependencies.
        for (const auto &item:layers) {
            auto &name=item.first;
            auto &layer=item.second;
            for (auto &path:layer->GetCompositionAssetDependencies()) requireMember(name,path,true);
            layer->Traverse(SdfPath::AbsoluteRootPath(),[&](const SdfPath &spec) {
                for (auto &field:layer->ListFields(spec)) {
                    auto &key=field.GetString();
                    check(key!="clips" && key!="expressionVariables" && key!="clipSets",
                          "USDZ clips and expression variables are unsupported");
                    if (key=="default" || key=="timeSamples" || key=="customData" ||
                        key=="assetInfo" || key=="customLayerData")
                        assets(name,layer->GetField(spec,field));
                }
            });
        }
    }
    SdfLayerRefPtr root() const { return layers.at(archive.first); }
};
}
