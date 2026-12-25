#pragma once
#include "model_io.h"
#include <chrono>
#include <thread>

// A trusted operator selects the source. Only the external process loads a
// DCC. Neither a .mote file nor an MCP request can launch a converter.
namespace mote::exchange {
inline NSDictionary *sceneSource(NSString *path,bool (^cancelled)()=nil) {
    NSString *ext=path.pathExtension.lowercaseString;
    auto file=fs::absolute(path.fileSystemRepresentation);
    check(fs::is_regular_file(file),"Expected a local scene file");
    if ([ext isEqual:@"moteimport"]) {
        NSData *bytes=dataFor(file,snapshotBytes);
        return [NSJSONSerialization JSONObjectWithData:bytes options:0 error:nullptr];
    }
    check([@[@"blend",@"fbx",@"obj",@"abc",@"ply",@"stl",@"usd",@"usda",@"usdc",@"usdz"] containsObject:ext],
          "Unsupported Blender scene format");
    check(fs::file_size(file)<=2ull*1024*MiB,"Scene exceeds the 2 GiB converter limit");
    NSString *host=NSProcessInfo.processInfo.environment[@"BLENDER"] ?: @"/Applications/Blender.app/Contents/MacOS/Blender";
    NSString *root=NSBundle.mainBundle.executablePath.stringByDeletingLastPathComponent;
    if ([NSBundle.mainBundle.bundlePath.pathExtension isEqual:@"app"])
        root=NSBundle.mainBundle.bundlePath.stringByDeletingLastPathComponent;
    auto script=[root.stringByDeletingLastPathComponent stringByAppendingPathComponent:@"blender/mote_engine.py"];
    check(host.isAbsolutePath && [NSFileManager.defaultManager isExecutableFileAtPath:host],
          "Install Blender or set BLENDER to its executable for this optional import.");
    check([NSFileManager.defaultManager isReadableFileAtPath:script],"Keep this build beside the Mote Blender adapter.");
    auto scratch=[NSTemporaryDirectory() stringByAppendingPathComponent:@"mote-scene-XXXXXX"];
    std::string dir=scratch.fileSystemRepresentation;
    check(mkdtemp(dir.data()),"Cannot create a scene staging folder");
    struct Cleanup {
        std::string path;
        ~Cleanup() { std::error_code ec; fs::remove_all(path,ec); }
    } cleanup{dir};
    auto folder=[NSString stringWithUTF8String:dir.c_str()];
    auto result=[folder stringByAppendingPathComponent:@"scene.json"];
    auto task=[NSTask new];
    task.executableURL=[NSURL fileURLWithPath:host];
    task.currentDirectoryURL=[NSURL fileURLWithPath:folder];
    task.arguments=@[@"--background",@"--factory-startup",@"--offline-mode",@"--disable-autoexec",
                     @"--python-exit-code",@"1",@"--python",script,@"--",@"--mote-exchange",
                     [NSString stringWithUTF8String:file.c_str()],result];
    task.environment=@{@"TMPDIR":folder,@"BLENDER_USER_RESOURCES":folder,@"PYTHONDONTWRITEBYTECODE":@"1",
                       @"HOME":folder,@"PATH":@"/usr/bin:/bin"};
    task.standardInput=NSFileHandle.fileHandleWithNullDevice;
    task.standardOutput=NSFileHandle.fileHandleWithNullDevice;
    task.standardError=NSFileHandle.fileHandleWithNullDevice;
    check([task launchAndReturnError:nullptr],"Unable to start Blender");
    auto until=std::chrono::steady_clock::now()+std::chrono::minutes(3);
    while (task.running) {
        bool stop=cancelled && cancelled();
        if (stop || std::chrono::steady_clock::now()>until) {
            [task terminate];
            [task waitUntilExit];
            throw std::runtime_error(stop?"Import cancelled":"Blender conversion timed out");
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(40));
    }
    check(task.terminationStatus==0,"Blender could not convert the file. Check the file, referenced assets and supported mesh types.");
    NSData *bytes=dataFor(result.fileSystemRepresentation,snapshotBytes);
    return [NSJSONSerialization JSONObjectWithData:bytes options:0 error:nullptr];
}

// Use the same frozen evaluation for all variants. Select the camera, light
// rig and material mode without reopening any external reference.
inline NSDictionary *sceneVariant(NSDictionary *source,NSDictionary *args) {
    auto options=resolvedOptions(@"import_scene",args);
    check([source isKindOfClass:NSDictionary.class] && [source[@"snapshot"] isKindOfClass:NSDictionary.class] &&
          [source[@"report"] isKindOfClass:NSDictionary.class],"Invalid scene conversion");
    NSMutableDictionary *doc=[source[@"snapshot"] mutableCopy], *report=[source[@"report"] mutableCopy];
    NSArray *views=report[@"views"];
    check([views isKindOfClass:NSArray.class] && [report[@"active"] isKindOfClass:NSNumber.class] &&
          [doc[@"materials"] isKindOfClass:NSArray.class],"Missing converted scene fields");
    NSUInteger index=[options[@"camera"] unsignedIntegerValue];
    if ([options[@"view"] isEqual:@"fit"]) check(!index,"Choose either a camera or frame scene");
    else if (!index) index=[report[@"active"] unsignedIntegerValue];
    check(index<views.count && [views[index] isKindOfClass:NSDictionary.class],"Camera not available");
    NSDictionary *view=views[index];
    for (NSString *key in @[@"width",@"height",@"camera"]) doc[key]=view[key];
    if ([options[@"lighting"] isEqual:@"source"]) {
        NSArray *lamps=report[@"source_lights"];
        NSDictionary *sky=report[@"source_environment"];
        check([lamps isKindOfClass:NSArray.class] && (lamps.count || sky),"No supported source lights or World. Use preview lighting.");
        if (lamps.count) doc[@"lights"]=lamps;
        else [doc removeObjectForKey:@"lights"];
        if (sky) doc[@"environment"]=sky;
        else [doc removeObjectForKey:@"environment"];
    } else {
        [doc removeObjectForKey:@"environment"];
        check(view[@"light"]!=nil,"Missing preview light");
        doc[@"lights"]=@[view[@"light"]];
    }
    if (![options[@"shading"] isEqual:@"mapped"]) {
        auto materials=[NSMutableArray array];
        for (id surface in doc[@"materials"]) {
            check([surface isKindOfClass:NSDictionary.class],"Invalid imported surface");
            NSMutableDictionary *item=[surface mutableCopy];
            // A map gain alone is not a constant light source.
            if ([item[@"maps"] isKindOfClass:NSDictionary.class] && item[@"maps"][@"emission"])
                [item removeObjectForKey:@"emission"];
            [item removeObjectForKey:@"maps"];
            if ([options[@"shading"] isEqual:@"clay"]) [materials addObject:@{@"kind":@"diffuse",@"color":@[@.55,@.55,@.55]}];
            else [materials addObject:item];
        }
        if ([options[@"shading"] isEqual:@"clay"]) {
            // Glass-specific transparent shadows must not leak into clay.
            NSMutableArray *instances=[NSMutableArray array];
            for (id item in doc[@"instances"]) {
                check([item isKindOfClass:NSDictionary.class],"Invalid imported instance");
                NSMutableDictionary *copy=[item mutableCopy];
                [copy removeObjectForKey:@"visibility"];
                [instances addObject:copy];
            }
            doc[@"instances"]=instances;
        }
        doc[@"materials"]=materials;
        [doc removeObjectForKey:@"textures"];
    }
    if ([options[@"normals"] isEqual:@"flat"]) {
        check([doc[@"meshes"] isKindOfClass:NSArray.class],"Missing meshes");
        NSMutableArray *meshes=[NSMutableArray array];
        for (id item in doc[@"meshes"]) {
            check([item isKindOfClass:NSDictionary.class],"Invalid imported mesh");
            auto mesh=[item mutableCopy];
            [mesh removeObjectForKey:@"normals"];
            [meshes addObject:mesh];
        }
        doc[@"meshes"]=meshes;
    }
    report[@"settings"]=options;
    report[@"selected"]=@(index);
    return @{@"snapshot":doc,@"report":report};
}
}
