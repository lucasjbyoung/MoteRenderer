#pragma once
#include "model_io.h"
#include <thread>
#include <chrono>
#include <signal.h>

namespace mote::exchange::abc {
inline NSDictionary *read(Model &model,bool (^cancelled)()) {
    // The only executable is the sibling of the CLI or of the running app.
    NSString *exe=[NSBundle.mainBundle.executablePath.stringByDeletingLastPathComponent
                      stringByAppendingPathComponent:@"mote-abc"];
    auto fm=NSFileManager.defaultManager;
    check([fm isExecutableFileAtPath:exe],"Native Alembic reader unavailable. Build with make alembic or use the Blender converter.");
    std::string temp=[NSTemporaryDirectory() stringByAppendingPathComponent:@"mote-abc-XXXXXX"].fileSystemRepresentation;
    check(mkdtemp(temp.data()),"Cannot stage Alembic sample");
    struct Remove {
        fs::path path;
        ~Remove(){std::error_code ec;fs::remove_all(path,ec);}
    } cleanup{temp};
    NSString *dir=studio::label(temp);
    NSString *input=[dir stringByAppendingPathComponent:@"input.abc"];
    NSString *out=[dir stringByAppendingPathComponent:@"result.json"];
    NSString *log=[dir stringByAppendingPathComponent:@"diagnostic.txt"];
    check([model.input writeToFile:input atomically:NO] && [fm createFileAtPath:out contents:nil attributes:nil] &&
          [fm createFileAtPath:log contents:nil attributes:nil],"Cannot stage Alembic cache");
    auto task=[NSTask new];
    task.executableURL=[NSURL fileURLWithPath:exe];
    task.currentDirectoryURL=[NSURL fileURLWithPath:dir];
    bool animated=[model.options[@"mode"] isEqual:@"animation"];
    check(animated || [model.options[@"fps"] isEqual:@"24"],"Choose animation mode to set the Alembic frame rate");
    NSArray *rate=[model.options[@"fps"] componentsSeparatedByString:@"/"];
    task.arguments=@[input,[model.options[@"seconds"] stringValue] ?: @"first",
                     [@(model.scale) stringValue],model.options[@"up_axis"],model.options[@"normals"],
                     animated?rate[0]:@"0",rate.count==2?rate[1]:@"1"];
    task.standardInput=NSFileHandle.fileHandleWithNullDevice;
    task.standardOutput=[NSFileHandle fileHandleForWritingAtPath:out];
    task.standardError=[NSFileHandle fileHandleForWritingAtPath:log];
    task.environment=@{@"PATH":@"/usr/bin:/bin",@"HOME":dir,@"TMPDIR":dir};
    check([task launchAndReturnError:nullptr],"Unable to start the Alembic reader");
    auto until=std::chrono::steady_clock::now()+std::chrono::seconds(30);
    while (task.running) {
        bool stop=cancelled && cancelled();
        if (stop || std::chrono::steady_clock::now()>until) {
            [task terminate]; [task waitUntilExit];
            throw std::runtime_error(stop?"Alembic import cancelled":"Alembic import timed out");
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    [task.standardOutput closeFile];
    [task.standardError closeFile];
    if (task.terminationStatus!=0) {
        NSFileHandle *file=[NSFileHandle fileHandleForReadingAtPath:log];
        NSString *reason=[[NSString alloc] initWithData:[file readDataOfLength:512] encoding:NSUTF8StringEncoding];
        throw std::runtime_error(reason.length ? reason.UTF8String : "Cannot read this Alembic cache");
    }
    NSDictionary *data=[NSJSONSerialization JSONObjectWithData:dataFor(out.fileSystemRepresentation,64*MiB)
                                                        options:0 error:nullptr];
    check([data isKindOfClass:NSDictionary.class] && [data[@"items"] isKindOfClass:NSArray.class],
          "Invalid Alembic response");
    check(animated==(data[@"animation"]!=nil),"Alembic reader version mismatch");
    [model.names addObject:@"Clay"];
    [model.materials addObject:@{@"kind":@"diffuse",@"color":@[@.58,@.60,@.64]}];
    for (NSDictionary *item in data[@"items"]) {
        NSDictionary *mesh=item[@"mesh"];
        NSArray *points=mesh[@"vertices"];
        model.reserveGeometry(points.count,[mesh[@"indices"] count]/3);
        for (NSArray *p in (animated?item[@"bounds"]:points))
            model.bounds.include(double3{[p[0] doubleValue],[p[1] doubleValue],[p[2] doubleValue]});
        model.instance(item[@"name"],unsigned(model.meshes.count),0,item[@"transform"]);
        [model.meshes addObject:mesh];
    }
    if (animated) {
        model.extra[@"motion"]=data[@"motion"];
        [model.warnings addObject:@"Clay, with one light rig fitted to the sampled bounds. Transforms interpolate in world space."];
    } else [model.warnings addObject:@"One static polygon pose with clay and a fitted light rig. Materials and animation tracks are excluded."];
    [model.warnings addObjectsFromArray:data[@"warnings"]];
    model.extra[@"reader"]=@"Alembic Ogawa";
    for (NSString *key in @[@"start",@"end",@"seconds"]) model.extra[key]=data[key];
    model.skipped[@"hidden"]=data[@"hidden"];
    model.skipped[@"non_mesh"]=data[@"skipped"];
    return model.finish(unsigned(model.meshes.count),nil,data[@"animation"]);
}
}
