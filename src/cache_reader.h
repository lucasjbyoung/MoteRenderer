#pragma once
#include "model_io.h"
#include <thread>
#include <chrono>
#include <signal.h>
#include <libproc.h>

namespace mote::exchange {
inline NSDictionary *runCacheReader(Model &model,bool (^cancelled)(),NSArray *arguments,bool volume,NSArray *files=nil) {
    // The only executable is the sibling of the CLI or of the running app.
    NSString *exe=[NSBundle.mainBundle.executablePath.stringByDeletingLastPathComponent
                      stringByAppendingPathComponent:volume?@"mote-vdb":@"mote-abc"];
    auto fm=NSFileManager.defaultManager;
    check([fm isExecutableFileAtPath:exe],volume?"OpenVDB reader unavailable. Run make openvdb and package with WITH_VDB=1.":"Native Alembic reader unavailable. Build with make alembic or use the Blender converter.");
    std::string temp=[NSTemporaryDirectory() stringByAppendingPathComponent:@"mote-cache-XXXXXX"].fileSystemRepresentation;
    check(mkdtemp(temp.data()),"Cannot stage sample");
    struct Remove {
        fs::path path;
        ~Remove(){std::error_code ec;fs::remove_all(path,ec);}
    } cleanup{temp};
    NSString *dir=studio::label(temp);
    NSString *input=[dir stringByAppendingPathComponent:volume?@"input.vdb":@"input.abc"];
    NSString *out=[dir stringByAppendingPathComponent:@"result.json"];
    NSString *log=[dir stringByAppendingPathComponent:@"diagnostic.txt"];
    check([model.input writeToFile:input atomically:NO] && [fm createFileAtPath:out contents:nil attributes:nil] &&
          [fm createFileAtPath:log contents:nil attributes:nil],"Cannot stage cache");
    auto task=[NSTask new];
    task.executableURL=[NSURL fileURLWithPath:exe];
    task.currentDirectoryURL=[NSURL fileURLWithPath:dir];
    NSMutableArray *params=[[@[input] arrayByAddingObjectsFromArray:arguments] mutableCopy];
    check(files.count<=15,"OpenVDB supports at most 16 files");
    size_t total=model.input.length;
    for (NSString *path in files) @autoreleasepool {
        check(!cancelled || !cancelled(),"Cache import cancelled");
        check([path.pathExtension.lowercaseString isEqual:@"vdb"],"Expected a .vdb frame");
        NSData *bytes=dataFor(path.fileSystemRepresentation,32*MiB);
        total+=bytes.length;
        check(total<=128*MiB,"OpenVDB files exceed 128 MiB in total");
        NSString *copy=[dir stringByAppendingPathComponent:[NSString stringWithFormat:@"%lu.vdb",params.count]];
        check([bytes writeToFile:copy atomically:NO],"Cannot stage volume frame");
        [params addObject:copy];
    }
    task.arguments=params;
    task.standardInput=NSFileHandle.fileHandleWithNullDevice;
    task.standardOutput=[NSFileHandle fileHandleForWritingAtPath:out];
    task.standardError=[NSFileHandle fileHandleForWritingAtPath:log];
    task.environment=@{@"PATH":@"/usr/bin:/bin",@"HOME":dir,@"TMPDIR":dir};
    check([task launchAndReturnError:nullptr],"Unable to start the cache reader");
    auto until=std::chrono::steady_clock::now()+std::chrono::seconds(30);
    while (task.running) {
        bool stop=cancelled && cancelled();
        if (volume) {
            proc_taskinfo info{};
            if (proc_pidinfo(task.processIdentifier,PROC_PIDTASKINFO,0,&info,sizeof(info))==sizeof(info) &&
                info.pti_resident_size>512*MiB) {
                if (task.running) kill(task.processIdentifier,SIGKILL);
                [task waitUntilExit];
                throw std::runtime_error("OpenVDB reader exceeded 512 MiB resident memory");
            }
        }
        if (stop || std::chrono::steady_clock::now()>until) {
            if (task.running) kill(task.processIdentifier,SIGKILL);
             [task waitUntilExit];
            throw std::runtime_error(stop?"Cache import cancelled":"Cache import timed out");
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    [task.standardOutput closeFile];
    [task.standardError closeFile];
    if (task.terminationStatus!=0) {
        NSFileHandle *file=[NSFileHandle fileHandleForReadingAtPath:log];
        NSString *reason=[[NSString alloc] initWithData:[file readDataOfLength:512] encoding:NSUTF8StringEncoding];
        throw std::runtime_error(reason.length ? reason.UTF8String : (volume?"Cannot read this OpenVDB file":"Cannot read this Alembic cache"));
    }
    NSDictionary *data=[NSJSONSerialization JSONObjectWithData:dataFor(out.fileSystemRepresentation,volume?48*MiB:64*MiB)
                                                        options:0 error:nullptr];
    check([data isKindOfClass:NSDictionary.class],"Invalid cache response");
    return data;
}
}
