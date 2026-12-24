#import <Foundation/Foundation.h>
NS_ASSUME_NONNULL_BEGIN

// One submission queue per engine. Cancellation is safe from the UI thread.
@interface MRJob : NSObject
- (void)cancel;
@end

@interface MRImage : NSObject
@property(nonatomic,readonly) NSData *rgba;
@property(nonatomic,readonly,nullable) NSData *geometry;
@property(nonatomic,readonly) NSUInteger width, height, samples;
@property(nonatomic,readonly) double gpuMilliseconds;
- (BOOL)encodeAt:(NSString *)stem error:(NSError **)error;
@end

typedef void (^MRProgress)(NSUInteger completed, MRImage * _Nullable preview);
@interface MREngine : NSObject
+ (NSDictionary<NSString *,NSDictionary *> *)options;
+ (BOOL)hasEXR;
+ (BOOL)validate:(NSDictionary<NSString *,id> *)scene error:(NSError **)error;
- (nullable MRImage *)render:(NSDictionary<NSString *,id> *)scene
                   settings:(NSDictionary<NSString *,id> *)settings
                        job:(MRJob *)job
                   progress:(MRProgress)progress
                      error:(NSError **)error;
@end
NS_ASSUME_NONNULL_END
