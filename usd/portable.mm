// A scene interchange process. Keep USD and TBB outside the Swift/Metal process.
#import <Foundation/Foundation.h>
#include <pxr/base/plug/registry.h>
#include <filesystem>
#include <iostream>
#include "../src/scene.h"

namespace mote {
Snapshot loadStage(const char *);
int exportStage(int,const char *const *);
void writeSnapshot(const Snapshot &);
}

int main(int argc,char **argv) {
    @autoreleasepool {
        try {
            namespace fs=std::filesystem;
            using mote::check;
            const auto index=fs::canonical(NSBundle.mainBundle.executablePath.fileSystemRepresentation)
                .parent_path().parent_path()/"Resources/OpenUSD/plugInfo.json";
            check(fs::is_regular_file(index),"Missing packaged OpenUSD resources");
            pxr::PlugRegistry::GetInstance().RegisterPlugins(index.string());
            if (argc>=2 && std::string(argv[1])=="export-scene") return mote::exportStage(argc,argv);
            check(argc==3 && std::string(argv[1])=="snapshot","Expected snapshot STAGE.usd or export-scene SHOT.mote");
            NSString *input=[NSString stringWithUTF8String:argv[2]];
            check(input && [@[@"usd",@"usda",@"usdc",@"usdz"] containsObject:input.pathExtension.lowercaseString],
                  "Expected USD, USDA, USDC or USDZ");
            check(fs::is_regular_file(argv[2]) && fs::file_size(argv[2])<=128ull*1024*1024,
                  "Choose a regular USD root layer up to 128 MiB");
            mote::writeSnapshot(mote::loadStage(argv[2]));
            return 0;
        } catch (const std::exception &e) {
            std::cerr << e.what() << '\n';
            return 1;
        }
    }
}
