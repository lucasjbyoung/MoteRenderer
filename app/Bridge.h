#import <Foundation/Foundation.h>
NS_ASSUME_NONNULL_BEGIN

// One submission queue per engine. Cancellation is safe from the UI thread.
@interface MRJob : NSObject
- (void)cancel;
@property(nonatomic,readonly) bool cancelled;
@end

// One scrub session per gesture. The engine compiles the tracks on first use.
@interface MRScrub : MRJob
@end

@interface MRImage : NSObject
@property(nonatomic,readonly,nullable) NSDictionary<NSString *,id> *interiors;
@property(nonatomic,readonly,nullable) NSDictionary<NSString *,id> *mediumStats;
@property(nonatomic,readonly) NSData *rgba;
@property(nonatomic,readonly,nullable) NSData *geometry;
@property(nonatomic,readonly) NSUInteger width, height, samples;
@property(nonatomic,readonly) double gpuMilliseconds;
@property(nonatomic,readonly) double libraryMilliseconds, pipelineMilliseconds, accelerationWallMilliseconds;
@property(nonatomic,readonly) NSUInteger librariesCreated, pipelinesCreated;
@property(nonatomic,readonly) BOOL accelerationReused, meshesReused;
- (BOOL)writePassesAt:(NSString *)folder format:(NSString *)format error:(NSError **)error;
- (nullable NSData *)previewPNGWithError:(NSError **)error;
- (BOOL)encodeAt:(NSString *)stem error:(NSError **)error;
@end

typedef void (^MRProgress)(NSUInteger completed, MRImage * _Nullable preview);
@interface MRPose : NSObject
@property(nonatomic,readonly) NSDictionary<NSString *,id> *camera;
@end

@interface MRViewport : NSObject
@property(nonatomic,readonly) MRPose *initial;
- (BOOL)prepareFramingWithError:(NSError **)error;
- (nullable instancetype)initWithScene:(NSDictionary<NSString *,id> *)scene
                              settings:(NSDictionary<NSString *,id> *)settings error:(NSError **)error;
- (nullable MRPose *)moveFrom:(MRPose *)base options:(NSDictionary<NSString *,id> *)options error:(NSError **)error;
@end

@interface MREngine : NSObject
+ (nullable NSDictionary<NSString *,id> *)moviePlan:(NSDictionary<NSString *,id> *)info
    options:(NSDictionary<NSString *,id> *)options error:(NSError **)error;
+ (nullable NSDictionary<NSString *,id> *)movieSource:(NSString *)folder error:(NSError **)error;
+ (nullable NSDictionary<NSString *,id> *)exportMovie:(NSString *)folder
    options:(NSDictionary<NSString *,id> *)options destination:(NSString *)destination
    identity:(nullable NSString *)identity job:(MRJob *)job
    progress:(void (^)(NSInteger,NSInteger))progress error:(NSError **)error;
+ (nullable NSDictionary<NSString *,id> *)imageNames:(NSDictionary<NSString *,id> *)info
    options:(NSDictionary<NSString *,id> *)options error:(NSError **)error;
+ (BOOL)renderImages:(NSDictionary<NSString *,id> *)scene
           settings:(NSDictionary<NSString *,id> *)settings range:(NSDictionary<NSString *,id> *)range
           options:(NSDictionary<NSString *,id> *)options destination:(NSString *)destination
           job:(MRJob *)job progress:(void (^)(NSInteger,NSInteger,NSInteger))progress error:(NSError **)error;
+ (nullable NSDictionary<NSString *,id> *)exportSequence:(NSString *)source
    options:(NSDictionary<NSString *,id> *)options destination:(nullable NSString *)destination
    identity:(nullable NSString *)identity job:(MRJob *)job
    progress:(void (^)(NSInteger,NSInteger))progress error:(NSError **)error;
+ (nullable NSDictionary<NSString *,id> *)sequencePlan:(NSDictionary<NSString *,id> *)scene
    settings:(NSDictionary<NSString *,id> *)settings range:(NSDictionary<NSString *,id> *)range error:(NSError **)error;
+ (nullable NSData *)sequenceFrame:(NSString *)folder identity:(NSString *)identity
    frame:(NSInteger)frame raw:(BOOL)raw error:(NSError **)error;
+ (nullable NSData *)contactSheet:(NSString *)folder page:(NSInteger)page error:(NSError **)error;
@property(class,nonatomic,readonly) NSUInteger snapshotLimit;
+ (nullable NSDictionary<NSString *,id> *)sequence:(NSDictionary<NSString *,id> *)scene
           settings:(NSDictionary<NSString *,id> *)settings range:(NSDictionary<NSString *,id> *)range
           folder:(NSString *)folder resume:(BOOL)resume job:(MRJob *)job pause:(MRJob *)pause
           progress:(void (^)(NSDictionary<NSString *,id> *))progress error:(NSError **)error;
+ (NSDictionary<NSString *,NSDictionary *> *)finishOptions;
+ (nullable NSDictionary<NSString *,NSData *> *)finish:(MRImage *)image settings:(NSDictionary<NSString *,id> *)settings
                                                    job:(MRJob *)job error:(NSError **)error;
+ (NSDictionary<NSString *,NSDictionary *> *)sceneOptions;
+ (nullable NSDictionary<NSString *,id> *)sceneSource:(NSString *)path job:(MRJob *)job error:(NSError **)error;
+ (nullable NSDictionary<NSString *,id> *)sceneVariant:(NSDictionary<NSString *,id> *)source
                                              settings:(NSDictionary<NSString *,id> *)settings error:(NSError **)error;
+ (NSDictionary<NSString *,NSDictionary *> *)importOptionsForFile:(NSString *)file NS_SWIFT_NAME(importOptions(file:));
+ (nullable NSDictionary<NSString *,id> *)convertModel:(NSString *)path
                                             settings:(NSDictionary<NSString *,id> *)settings
                                                links:(NSDictionary<NSNumber *,NSString *> *)links frames:(NSArray<NSString *> *)frames job:(MRJob *)job
                                                error:(NSError **)error;
- (nullable MRImage *)scrub:(MRScrub *)session scene:(NSDictionary<NSString *,id> *)scene
                      frame:(double)frame settings:(NSDictionary<NSString *,id> *)settings error:(NSError **)error;
- (nullable MRImage *)preview:(MRViewport *)viewport pose:(MRPose *)pose
                      samples:(NSUInteger)samples error:(NSError **)error;
+ (NSDictionary<NSString *,NSDictionary *> *)options;
+ (NSDictionary<NSString *,NSDictionary *> *)hairFields;
+ (NSDictionary<NSString *,NSArray *> *)fireColours;
+ (NSDictionary<NSString *,id> *)presetRegistry;
+ (nullable NSDictionary<NSString *,id> *)validatedWorkflow:(NSData *)data error:(NSError **)error;
+ (nullable NSDictionary<NSString *,id> *)validatedPreset:(NSDictionary<NSString *,id> *)document error:(NSError **)error;
+ (NSDictionary<NSString *,NSDictionary *> *)surfaceSockets;
+ (BOOL)hasEXR;
+ (nullable NSDictionary<NSString *,id> *)exportModel:(NSDictionary<NSString *,id> *)scene
                                               format:(NSString *)format units:(NSString *)units upAxis:(NSString *)axis
                                               allowLossy:(BOOL)allow
                                               folder:(nullable NSString *)folder error:(NSError **)error;
+ (BOOL)validate:(NSDictionary<NSString *,id> *)scene error:(NSError **)error;
- (nullable MRImage *)render:(NSDictionary<NSString *,id> *)scene
                   settings:(NSDictionary<NSString *,id> *)settings
                        job:(MRJob *)job
                       time:(nullable NSNumber *)time previews:(BOOL)previews
                   progress:(MRProgress)progress
                      error:(NSError **)error;
@end
NS_ASSUME_NONNULL_END
