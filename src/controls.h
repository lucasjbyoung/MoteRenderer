#pragma once
#import <Foundation/Foundation.h>
#ifdef MOTE_PBR
#include "pbr_controls.h"
#endif

// Host-free interchange vocabulary. Both the CLI and the stdio adapter consume
// this registry. Geometry and cross-field constraints stay in native validation.
namespace mote {
constexpr size_t snapshotBytes=256ull*1024*1024;
inline NSArray *fogOverlapNames() { return @[@"separate",@"add",@"first",@"second"]; }
inline NSDictionary *controls() {
    static NSDictionary *const registry=[]() {
        auto integer=[](uint lo,uint hi,NSNumber *initial,NSString *description) {
            NSMutableDictionary *d=[@{@"type":@"integer",@"minimum":@(lo),@"maximum":@(hi),
                                      @"description":description} mutableCopy];
            if (initial) d[@"default"]=initial;
            return d;
        };
        auto option=[](NSArray *choices,NSString *description) {
            return @{@"type":@"string",@"enum":choices,@"default":choices[0],@"description":description};
        };
        NSDictionary *render=@{
            @"backend":option(@[@"metal",@"cpu"],@"Metal ray tracing or CPU reference. No fallback."),
            @"spp":integer(1,65536,@32,@"Camera samples per pixel."),
            @"seed":integer(0,UINT_MAX,@42,@"Deterministic unsigned sampling seed."),
            @"seed_mode":option(@[@"locked",@"per_frame"],@"Locked or scrambled by the integer frame. Stills use the original seed."),
            @"filter":option(@[@"box",@"tent",@"gaussian"],@"Normalized pixel filter. Tent is separable. Circular Gaussian stops at three sigma."),
            @"filter_radius":integer(0,4000,@0,@"Support radius in thousandths of a pixel. Auto (0) uses 500 box, 1000 tent or 1500 Gaussian."),
            @"width":integer(1,16384,nil,@"Film width in pixels. Set with height, otherwise use scene dimensions."),
            @"height":integer(1,16384,nil,@"Film height in pixels. Overrides preserve the authored frustum."),
            @"format":option(@[@"images",@"raw",@"all"],@"Images include PNG and optional OpenEXR. Raw gives linear binary data."),
            @"hit_order":option(@[@"fast",@"stable"],@"Stable Metal breaks equal-distance triangle ties by instance then primitive ID at extra cost. CPU always uses this order."),
            @"light_sampling":option(@[@"power",@"uniform"],@"Flux-weighted selection with 1/8 uniform support and a unit-sphere proxy for suns, or equal probabilities."),
            @"aovs":option(@[@"none",@"geometry",@"sampling",@"all",@"motion"],@"Geometry adds pinhole depth, normals and snapshot IDs. Sampling adds counts and luminance statistics. All enables both. Motion needs an animated shot and adds projected vectors to geometry."),
            @"noise_permille":integer(0,1000,@0,@"Pilot estimate of target luminance standard error in thousandths of max(mean, 0.01). Zero disables adaptation."),
            @"min_spp":integer(1,65536,@4,@"Minimum beauty samples per pixel when adaptive. Must not exceed spp when enabled."),
            @"pilot_spp":integer(4,256,@16,@"Independent samples per pixel used only to estimate allocation. Excluded from beauty."),
            @"depth":integer(1,64,@10,@"Maximum scattering events. Low values truncate indirect energy."),
            @"roulette":integer(1,65,@3,@"First scattering event for Russian roulette. Above depth disables it."),
            @"sampler":option(@[@"stratified",@"independent"],@"Scrambled film and first light samples or independent jitter.")
        };
        auto vector=[](NSString *description) {
            return @{@"type":@"array",@"items":@{@"type":@"number"},@"minItems":@3,@"maxItems":@3,
                     @"description":description};
        };
        auto record=[](NSString *required,NSDictionary *properties) {
            return @{@"type":@"object",@"required":(required.length?[required componentsSeparatedByString:@" "]:@[]),
                     @"properties":properties,@"additionalProperties":@NO};
        };
        auto index=integer(0,UINT_MAX,nil,@"Zero-based table index.");
        NSDictionary *camera=record(@"eye forward right up",@{
            @"eye":vector(@"Camera position in metres."),
            @"forward":vector(@"Unit optical axis. All three axes must be orthogonal."),
            @"right":vector(@"Horizontal half-span at unit distance."),
            @"up":vector(@"Vertical half-span at unit distance."),
            @"shift":@{@"type":@"array",@"items":@{@"type":@"number"},@"minItems":@2,@"maxItems":@2,
                       @"default":@[@0,@0],@"description":@"XY offset in camera half-spans."},
            @"radius":@{@"type":@"number",@"minimum":@0,@"default":@0,@"description":@"Pupil radius in metres. Zero is pinhole."},
            @"near_clip":@{@"type":@"number",@"minimum":@0,@"maximum":@1000000,@"default":@0,
                           @"description":@"Primary visibility starts at this axial distance in metres. Zero disables clipping."},
            @"far_clip":@{@"type":@"number",@"minimum":@0,@"maximum":@1000000,@"default":@0,
                          @"description":@"End primary visibility at this axial distance in metres, beyond near_clip. Zero disables the far plane."},
            @"focus":@{@"type":@"number",@"default":@0,@"description":@"Axial metres. Must be positive with nonzero radius."}
        });
        auto strength=[](NSString *desc) {
            return @{@"type":@"array",@"minItems":@3,@"maxItems":@3,
                     @"items":@{@"type":@"number",@"minimum":@0},@"description":desc};
        };
        NSDictionary *displayName=@{@"type":@"string",@"minLength":@1,@"maxLength":@128,
            @"description":@"Optional display name, up to 128 UTF-16 units. Omit for automatic naming. Independent of shot ID."};
        NSDictionary *folder=@{@"type":@"string",@"minLength":@1,@"maxLength":@256,
            @"description":@"Optional outline path, up to eight /-separated names of 64 UTF-16 units each, 256 total. Omit for root. Does not transform geometry."};
        NSDictionary *lightFields=@{
            @"label":displayName,@"group":folder,
            @"kind":option(@[@"rectangle",@"point",@"sun"],@"Emitter shape. Rectangle when omitted."),
            @"center":vector(@"Rectangle or point centre in metres."),@"u":vector(@"First half-edge in metres."),
            @"v":vector(@"Orthogonal second half-edge. Emission faces u cross v."),
            @"emission":strength(@"Linear RGB radiance."),
            @"intensity":strength(@"Linear RGB point intensity in W/sr, up to 1e20."),
            @"radius":@{@"type":@"number",@"minimum":@0,@"maximum":@1e6,@"default":@0,
                        @"description":@"Sphere radius in metres. Zero is an ideal point. Positive minimum 1e-6."},
            @"direction":vector(@"Unit vector from the scene towards the sun."),
            @"irradiance":strength(@"Linear RGB solar irradiance on a facing surface in W/m², up to 1e20."),
            @"angle":@{@"type":@"number",@"minimum":@0,@"maximum":@(M_PI),@"default":@0,
                       @"description":@"Full angular diameter in radians. Zero is directional. Positive minimum 1e-6."}};
        auto shape=[&](NSString *kind,NSString *required,NSString *extra) {
            NSMutableDictionary *fields=[@{@"kind":@{@"const":kind}} mutableCopy];
            for (NSString *key in [[required stringByAppendingFormat:@" %@",extra] componentsSeparatedByString:@" "])
                if (key.length && ![key isEqual:@"kind"]) fields[key]=lightFields[key];
            fields[@"label"]=displayName; fields[@"group"]=folder;
            return record(required,fields);
        };
        NSMutableDictionary *light=[record(@"",lightFields) mutableCopy];
        light[@"oneOf"]=@[shape(@"rectangle",@"center u v emission",@""),
                          shape(@"point",@"kind center intensity",@"radius"),
                          shape(@"sun",@"kind direction irradiance",@"angle")];
        auto fogRGB=[](NSString *description) {
            return @{@"type":@"array",@"items":@{@"type":@"number",@"minimum":@0,@"maximum":@1000000},
                     @"minItems":@3,@"maxItems":@3,@"default":@[@0,@0,@0],@"description":description};
        };
        NSDictionary *density=record(@"profile",@{
            @"storage":@{@"type":@"string",@"enum":@[@"auto",@"dense",@"sparse"],@"default":@"auto",
                         @"description":@"Render layout. Sparse skips empty 4x4x4 tiles. Auto favours dense for small, busy, scattering or oblique grids."},
            @"profile":@{@"type":@"string",@"enum":@[@"bank",@"billows",@"wisps",@"custom"],
                         @"description":@"Local box only. Omit density for uniform fog. Bank fades upwards. Billows uses fixed 3D lobes. Wisps uses three ribbons. Custom requires resolution and values."},
            @"scale":@{@"type":@"number",@"minimum":@0,@"maximum":@16,@"default":@1,
                       @"description":@"Multiply absorption, scattering and emission together."},
            @"resolution":@{@"type":@"array",@"minItems":@3,@"maxItems":@3,
                            @"items":@{@"type":@"integer",@"minimum":@1,@"maximum":@64},
                            @"description":@"Custom only. Cell counts along X, Y and Z."},
            @"values":@{@"type":@"array",@"minItems":@1,@"maxItems":@262144,
                        @"items":@{@"type":@"number",@"minimum":@0,@"maximum":@16},
                        @"description":@"Custom only. One multiplier per cell from the lower corner, X fastest, then Y, then Z."}});
        NSDictionary *thermal=record(@"",@{
            @"weighting":option(@[@"density",@"independent"],@"Density scales thermal light by the final smoke density. Independent integrates light per metre, including cells without smoke. Temperature mapped from density still uses density to choose kelvin. Uniform boxes have unit density."),
            @"colour_ramp":@{@"type":@"array",@"minItems":@2,@"maxItems":@16,
                @"x-mote-presets":@{
                    @"Lagoon":@[@{@"kelvin":@1200,@"rgb":@[@0,@0,@0]},
                                 @{@"kelvin":@2000,@"rgb":@[@0.002,@0.012,@0.085]},
                                 @{@"kelvin":@2600,@"rgb":@[@0.003,@0.49,@0.63]},
                                 @{@"kelvin":@3400,@"rgb":@[@1.7,@3.6,@2.9]}],
                    @"Copper":@[@{@"kelvin":@1200,@"rgb":@[@0,@0,@0]},
                                 @{@"kelvin":@1950,@"rgb":@[@0.09,@0.002,@0.004]},
                                 @{@"kelvin":@2600,@"rgb":@[@0.91,@0.095,@0.011]},
                                 @{@"kelvin":@3400,@"rgb":@[@4.4,@2.15,@0.52]}],
                    @"Iris":@[@{@"kelvin":@1200,@"rgb":@[@0,@0,@0]},
                               @{@"kelvin":@1900,@"rgb":@[@0.035,@0.002,@0.12]},
                               @{@"kelvin":@2600,@"rgb":@[@0.35,@0.033,@0.81]},
                               @{@"kelvin":@3400,@"rgb":@[@4.1,@1.5,@0.85]}]},
                @"items":record(@"kelvin rgb",@{
                    @"kelvin":@{@"type":@"number",@"minimum":@1000,@"maximum":@12000},
                    @"rgb":@{@"type":@"array",@"minItems":@3,@"maxItems":@3,
                        @"items":@{@"type":@"number",@"minimum":@0,@"maximum":@1000000}}}),
                @"description":@"Optional strictly increasing Kelvin stops with linear Rec.709 RGB per metre at unit density and strength. Replaces blackbody. Interpolate before mixing, clamp outside, zero K stays dark. Incompatible with baked radiance in the base field or keys."},
            @"kelvin":@{@"type":@"number",@"minimum":@1000,@"maximum":@12000,@"default":@2200,
                @"description":@"Uniform temperature or high-density endpoint in K. Omit with values."},
            @"strength":@{@"type":@"number",@"minimum":@0,@"maximum":@256,@"default":@0.25,
                @"description":@"Blackbody luminance per metre at 3000 K and unit density, or multiplier for a colour ramp or baked RGB. Zero disables thermal emission."},
            @"base_kelvin":@{@"type":@"number",@"minimum":@1000,@"maximum":@12000,
                @"description":@"Enable linear temperature mapping from this low-density endpoint to kelvin. Requires a grid."},
            @"density_range":@{@"type":@"array",@"minItems":@2,@"maxItems":@2,
                @"items":@{@"type":@"number",@"minimum":@0,@"maximum":@256},@"default":@[@0,@1],
                @"description":@"Increasing scaled densities for the two temperatures. Clamp outside. Only with base_kelvin."},
            @"radiance":@{@"type":@"array",@"minItems":@1,@"maxItems":@262144,
                @"items":@{@"type":@"array",@"minItems":@3,@"maxItems":@3,
                    @"items":@{@"type":@"number",@"minimum":@0,@"maximum":@1000000}},
                @"description":@"Optional linear RGB per cell before strength and weighting. Overrides the source hue and intensity for mixtures. Requires values."},
            @"values":@{@"type":@"array",@"minItems":@1,@"maxItems":@262144,
                @"items":@{@"anyOf":@[@{@"const":@0},@{@"type":@"number",@"minimum":@1000,@"maximum":@12000}]},
                @"description":@"Local temperatures, X fastest. One per density cell, 0 for dark. Representative K for mixed sources."}
        });
        NSDictionary *uniformFog=@{
            @"extinction":@{@"type":@"number",@"minimum":@0,@"description":@"Inverse metres. Omit both box fields for global grey fog. Smooth closed glass displaces local and global fog. Use finite lights in global fog."},
            @"center":vector(@"World centre in metres. Requires size. Inside a supported solid, glass displaces fog."),
            @"size":@{@"type":@"array",@"minItems":@3,@"maxItems":@3,@"items":@{@"type":@"number",@"exclusiveMinimum":@0},
                      @"description":@"Positive full local X, Y and Z extents in metres. Requires center."},
            @"rotation":@{@"type":@"array",@"minItems":@3,@"maxItems":@3,@"default":@[@0,@0,@0],
                          @"items":@{@"type":@"number",@"minimum":@(-360),@"maximum":@360},
                          @"description":@"Local box only. Right-handed degrees about the centre, fixed world X then Y then Z. Rotates the field with the box."},
            @"absorption":fogRGB(@"Local box only. Linear RGB absorption per metre added to the grey medium."),
            @"scattering":fogRGB(@"Local box only. Linear RGB scattering per metre added to the grey medium. Uses g."),
            @"emission":fogRGB(@"Local box only. Isotropic linear RGB radiance emitted per metre, including at zero extinction."),
            @"albedo":@{@"type":@"number",@"minimum":@0,@"maximum":@1,@"description":@"Grey scattering albedo."},
            @"g":@{@"type":@"number",@"minimum":@(-.95),@"maximum":@.95,@"description":@"HG anisotropy. Positive scatters forward."}
        };
        NSMutableDictionary *fogFields=[uniformFog mutableCopy];
        [fogFields addEntriesFromDictionary:@{
            @"density":density,
            @"boundary":record(@"vertices indices",@{
                @"vertices":@{@"type":@"array",@"minItems":@4,@"maxItems":@34,
                    @"items":@{@"type":@"array",@"minItems":@3,@"maxItems":@3,
                        @"items":@{@"type":@"number",@"minimum":@0,@"maximum":@1}},
                    @"description":@"Local uniform fog only. Shared XYZ positions from 0 to 1 inside the box before rotation. Omit boundary for a full box."},
                @"indices":@{@"type":@"array",@"minItems":@12,@"maxItems":@192,
                    @"items":@{@"type":@"integer",@"minimum":@0,@"maximum":@33},
                    @"description":@"Zero-based outward triangles for one closed convex shell. Use every vertex."},
                @"mirror":option(@[@"none",@"x",@"y",@"z"],@"Reflect across a local midplane before rotation. Keep the original winding.")
            }),
            @"temperature":thermal,
        }];
        NSMutableDictionary *secondFields=[fogFields mutableCopy];
        NSMutableDictionary *second=[record(@"extinction albedo g center size",secondFields) mutableCopy];
        second[@"description"]=@"Optional second local region. Leave a clear gap unless overlap is enabled. Both boxes can carry independent grids and heat. Use animation.density_pair for motion with two grids. A uniform region can be convex. In a pair temperature requires density on the same box.";
        fogFields[@"second"]=second;
        fogFields[@"overlap"]=option(fogOverlapNames(),@"Requires second. Separate requires a clear gap. Add combines extinction, emission and both scattering lobes. First or second selects only that region wherever both are present, including a clear cutout.");
        NSDictionary *medium=record(@"extinction albedo g",fogFields);
        auto list=[](NSDictionary *entry,NSString *description) {
            return @{@"type":@"array",@"items":entry,@"minItems":@1,@"description":description};
        };
        auto name=@{@"type":@"string",@"minLength":@1,@"maxLength":@128,@"description":@"UV primvar name, up to 128 UTF-8 bytes."};
        auto meshArray=[&](NSDictionary *plain,NSString *layout) {
            NSMutableDictionary *fields=[@{@"count":integer(1,134217728,nil,@"Number of scalar indices or vectors."),
                @"zlib":@{@"type":@"string",@"contentEncoding":@"base64",@"description":layout}} mutableCopy];
            if ([layout hasPrefix:@"UInt32"]) fields[@"delta"]=@{@"type":@"boolean",@"default":@NO,
                @"description":@"Store differences modulo 2^32, starting from zero, before compression."};
            if ([layout hasPrefix:@"Float32 RGB pixels"])
                fields[@"encoding"]=@{@"type":@"string",@"enum":@[@"rgb8",@"rgb16f"],
                    @"description":@"Tile RGB only. Normalized bytes or IEEE binary16. Omit for float32. Space selects transfer."};
            auto packed=record(@"count zlib",fields);
            return @{@"oneOf":@[plain,packed],@"description":@"JSON or base64 zlib data. Little endian, 512 MiB aggregate unpacked budget."};
        };
        auto uv=record(@"name values indices",@{
            @"name":name,@"values":meshArray(list(@{@"type":@"array",@"minItems":@2,@"maxItems":@2,@"items":@{@"type":@"number"}},@"UV pairs, lower left origin."),@"Float32 pairs."),
            @"indices":meshArray(list(index,@"One UV index per triangle corner."),@"UInt32 indices.")});
        auto normals=record(@"values indices",@{@"values":meshArray(list(vector(@"Object-space shading normal."),@"Nonzero normals."),@"Float32 triples."),
                                        @"indices":meshArray(list(index,@"One normal index per triangle corner."),@"UInt32 indices.")});
        auto rgb=@{@"type":@"array",@"minItems":@3,@"maxItems":@3,@"items":@{@"type":@"number",@"minimum":@0,@"maximum":@1}};
        auto environment=record(@"width height pixels",@{
            @"width":integer(1,4096,nil,@"Latitude-longitude columns, up to 1,048,576 total pixels."),
            @"height":integer(1,2048,nil,@"Rows, north pole first."),
            @"pixels":list(light[@"properties"][@"emission"],@"Row-major linear Rec.709 radiance. Centre faces -Z, right points towards +X."),
            @"intensity":@{@"type":@"number",@"minimum":@0,@"default":@1,@"description":@"Linear multiplier for all rays."},
            @"rotation":@{@"type":@"number",@"minimum":@(-360),@"maximum":@360,@"default":@0,
                          @"description":@"Degrees around the vertical. Positive moves the image centre towards +X."},
            @"sampling":option(@[@"luminance",@"uniform",@"bsdf"],@"Sample by luminance and solid angle, solid angle alone, or scattering only.")
        });
        auto tile=record(@"number pixels",@{@"number":integer(1001,1999,nil,@"1001 + column + 10 times row. Use 1001 for a single image."),
                           @"pixels":meshArray(list(light[@"properties"][@"emission"],@"Bottom row first. [0,1] unless space is hdr."),@"Float32 RGB pixels, bottom row first.")});
        auto texture=record(@"width height tiles",@{
            @"width":integer(1,16384,nil,@"Width of every tile in pixels."),
            @"height":integer(1,16384,nil,@"Height of every tile in pixels."),
            @"tiles":list(tile,@"Equal-sized image tiles. Multiple tiles require udim addressing."),
            @"space":option(@[@"linear",@"srgb",@"raw",@"hdr"],@"Linear Rec.709, encoded sRGB, untransformed data, or linear HDR (graphs and emission, up to 65504)."),
            @"wrap":option(@[@"repeat",@"clamp",@"udim"],@"Address outside the unit square."),
            @"filter":option(@[@"trilinear",@"linear",@"nearest",@"anisotropic2",@"anisotropic4",@"anisotropic8",@"anisotropic16"],
                              @"Mip filtering for primary rays and ideal glass with flat or interpolated normals, bilinear, point or major-axis filtering with a 2, 4, 8 or 16 tap limit."),
            @"bias":@{@"type":@"number",@"minimum":@(-16),@"maximum":@16,@"default":@0,@"description":@"Trilinear and anisotropic mip level bias in stops."},
            @"missing":@{@"type":@"array",@"items":rgb[@"items"],@"minItems":@3,@"maxItems":@3,@"default":@[@0,@0,@0],
                         @"description":@"Missing UDIM fallback, already linear or raw."}});
        auto maps=@{@"type":@"object",@"additionalProperties":@NO,
                    @"dependentRequired":@{@"normal_y":@[@"normal"],@"strength":@[@"normal"],@"roughness_channel":@[@"roughness"]},
                    @"anyOf":@[@{@"required":@[@"color"]},@{@"required":@[@"emission"]},@{@"required":@[@"normal"]},@{@"required":@[@"roughness"]}],
                    @"properties":@{
            @"uv_set":@{@"type":@"string",@"minLength":@1,@"maxLength":@128,@"default":@"st",@"description":@"Named mesh UV set shared by maps."},
            @"color":integer(0,UINT_MAX-1,nil,@"Texture index. Multiplies diffuse or conductor RGB, or hair dye transmission at the strand root."),
            @"emission":integer(0,UINT_MAX-1,nil,@"Texture index. Multiplies diffuse mesh radiance, including HDR."),
            @"roughness":integer(0,UINT_MAX-1,nil,@"Raw texture index. Selected channel supplies perceptual roughness on metal or glass, squared to GGX alpha."),
            @"roughness_channel":option(@[@"red",@"green",@"blue"],@"Raw component for roughness. Requires roughness map."),
            @"normal":integer(0,UINT_MAX-1,nil,@"Raw tangent-space RGB normal texture index."),
            @"normal_y":option(@[@"positive",@"negative"],@"Positive green points along increasing V. Negative reverses it before normalization. Requires normal map."),
            @"strength":@{@"type":@"number",@"minimum":@0,@"maximum":@8,@"default":@1,@"description":@"Normal XY scale. Zero disables the map."}}};
        NSMutableDictionary *material=[record(@"kind color",@{
            @"label":displayName,@"group":folder,
            @"emission":strength(@"Two-sided diffuse mesh radiance. Defaults to black. Up to 1e20."),
            @"maps":maps,@"kind":@{@"type":@"string",@"enum":@[@"diffuse",@"conductor",@"dielectric",@"hair"]},
            @"color":@{@"type":@"array",@"minItems":@3,@"maxItems":@3,@"items":@{@"type":@"number",@"minimum":@0,@"maximum":@1},
                       @"description":@"Linear RGB albedo, conductor F0 or hair dye transmission across one diameter. White leaves pigment unchanged. Required but inactive on glass."},
            @"longitudinal_roughness":@{@"type":@"number",@"minimum":@.08,@"maximum":@1,@"default":@.3,
                @"description":@"Hair highlight spread along the root-to-tip axis."},
            @"azimuthal_roughness":@{@"type":@"number",@"minimum":@.05,@"maximum":@1,@"default":@.3,
                @"description":@"Hair scattering spread around the axis."},
            @"cuticle_tilt":@{@"type":@"number",@"minimum":@(-10),@"maximum":@10,@"default":@2,
                @"description":@"Signed cuticle tilt in degrees with respect to root-to-tip order."},
            @"melanin":@{@"type":@"number",@"minimum":@0,@"maximum":@10,@"default":@.5,
                @"description":@"Relative pigment concentration per fibre radius. Zero gives unpigmented hair."},
            @"redness":@{@"type":@"number",@"minimum":@0,@"maximum":@1,@"default":@.1,
                @"description":@"Pheomelanin fraction of hair pigment. Inactive when melanin is zero."},
            @"glass_scattering":option(@[@"single",@"multiple",@"nested"],@"Dielectric only. Single and Multiple use air outside rough glass. Nested follows multiple facet interactions between closed solids, using the enclosing index. Turn fog off and use constant roughness. Polished glass ignores this choice."),
            @"alpha":@{@"type":@"number",@"anyOf":@[@{@"const":@0},@{@"minimum":@.02,@"maximum":@1}],
                       @"description":@"GGX alpha. Required and nonzero on conductor. Defaults to zero for ideal glass. Omit for diffuse."},
            @"ior":@{@"type":@"number",@"minimum":@1.01,@"maximum":@3,@"description":@"Glass requires absolute IOR. Hair defaults to 1.55. The enclosing glass supplies the outside IOR for up to eight strictly nested or separated smooth or Nested glass objects with full visibility. Use axis-aligned uniformly scaled spheres or closed convex flat meshes (128 glass triangles total). Check interior_stats for air fallback."},
            @"absorption":@{@"type":@"array",@"minItems":@3,@"maxItems":@3,@"items":@{@"type":@"number",@"minimum":@0},
                            @"default":@[@0,@0,@0],@"description":@"Additional absorption in inverse metres for hair or closed glass."}
        }) mutableCopy];
        material[@"oneOf"]=@[
            @{@"properties":@{@"kind":@{@"const":@"diffuse"},@"emission":@{@"default":@[@0,@0,@0]},@"ior":@NO,@"absorption":@NO,@"alpha":@NO}},
            @{@"properties":@{@"kind":@{@"const":@"conductor"},@"emission":@NO,@"ior":@NO,@"absorption":@NO,
                              @"alpha":@{@"minimum":@.02}},@"required":@[@"alpha"]},
            @{@"properties":@{@"kind":@{@"const":@"dielectric"},@"emission":@NO,@"alpha":@{@"default":@0}},@"required":@[@"ior"]},
            @{@"properties":@{@"kind":@{@"const":@"hair"},@"emission":@NO,@"alpha":@NO,@"ior":@{@"default":@1.55},
                              @"maps":@{@"properties":@{@"roughness":@NO,@"normal":@NO,@"emission":@NO,
                                                        @"uv_set":@{@"const":@"st"}}}}}
        ];
        material[@"allOf"]=@[@{@"if":@{@"properties":@{@"kind":@{@"const":@"dielectric"}}},
                              @"else":@{@"properties":@{@"glass_scattering":@NO}}},
                            @{@"if":@{@"properties":@{@"kind":@{@"const":@"hair"}}},
                              @"else":@{@"properties":@{@"longitudinal_roughness":@NO,@"azimuthal_roughness":@NO,
                                                         @"cuticle_tilt":@NO,@"melanin":@NO,@"redness":@NO}}}];
#ifdef MOTE_PBR
        auto sockets=pbrSockets();
        auto inputs=[NSMutableDictionary dictionary];
        auto connection=record(@"node",@{@"node":name});
        for (NSString *key in sockets) {
            NSDictionary *field=sockets[key];
            NSString *type=field[@"type"];
            NSDictionary *value;
            if ([type isEqual:@"float"]) value=@{@"type":@"number",@"minimum":field[@"minimum"],@"maximum":field[@"maximum"]};
            else if ([type isEqual:@"boolean"]) value=@{@"type":@"boolean"};
            else value=[type isEqual:@"color3"]?rgb:vector(field[@"description"]);
            NSMutableDictionary *prop=[@{@"description":field[@"description"],@"socket_type":type,@"oneOf":@[value,connection]} mutableCopy];
            if ([type isEqual:@"boolean"]) prop[@"oneOf"]=@[value];
            if (field[@"default"]) prop[@"default"]=field[@"default"];
            inputs[key]=prop;
        }
        NSMutableDictionary *graph=[material[@"properties"] mutableCopy];
        graph[@"kind"]=@{@"type":@"string",@"enum":@[@"diffuse",@"conductor",@"dielectric",@"hair",@"open_pbr_surface"]};
        graph[@"inputs"]=@{@"type":@"object",@"additionalProperties":@NO,@"properties":inputs,@"default":@{}};
        NSDictionary *amount=@{@"type":@"number",@"minimum":@(-1e8),@"maximum":@1e8};
        graph[@"displacement"]=record(@"value",@{
            @"type":option(@[@"float",@"vector3"],@"Scalar along the normal or signed XYZ in the tangent, bitangent and normal frame. Vector displacement requires UVs."),
            @"value":@{@"oneOf":@[amount,vector(@"Signed tangent-space offset."),connection],
                       @"description":@"Metres before scale. Literal or a typed node link matching type."},
            @"scale":@{@"oneOf":@[amount,connection],@"default":@1,@"description":@"Scalar multiplier or float node link."}});
        graph[@"uv_set"]=@{@"type":@"string",@"default":@"st",@"description":@"One mesh UV set for surface nodes and tangent frames."};
        graph[@"nodes"]=@{@"type":@"object",@"maxProperties":@256,@"default":@{},
            @"description":@"Named typed nodes. A link is an object with one node key. See the patterns registry.",
            @"additionalProperties":record(@"op type inputs",@{
                @"op":@{@"type":@"string",@"enum":[[pbrPatterns() allKeys] sortedArrayUsingSelector:@selector(compare:)]},
                @"type":@{@"type":@"string",@"enum":@[@"float",@"color3",@"vector3",@"vector2"]},
                @"inputs":@{@"type":@"object"}})};
        material[@"properties"]=graph;
        material[@"required"]=@[@"kind"];
        NSMutableArray *variants=[NSMutableArray array];
        for (NSDictionary *item in material[@"oneOf"]) {
            NSMutableDictionary *params=[item[@"properties"] mutableCopy];
            params[@"inputs"]=params[@"uv_set"]=params[@"nodes"]=params[@"displacement"]=@NO;
            NSArray *needed=item[@"required"] ?: @[];
            [variants addObject:@{@"properties":params,@"required":[needed arrayByAddingObject:@"color"]}];
        }
        [variants addObject:@{@"properties":@{@"kind":@{@"const":@"open_pbr_surface"},@"emission":@NO,@"color":@NO,@"alpha":@NO,
                                              @"ior":@NO,@"absorption":@NO,@"maps":@NO}}];
        material[@"oneOf"]=variants;
#endif
        NSMutableDictionary *mesh=[record(@"",@{
            @"vessel":record(@"size wall base fill liquid",@{
                @"size":@{@"type":@"array",@"minItems":@3,@"maxItems":@3,
                          @"items":@{@"type":@"number",@"minimum":@0.001,@"maximum":@10000},
                          @"description":@"Outside width, height and depth in metres. Bottom centre pivot, local Y up. One static tank with an orthogonal transform."},
                @"wall":@{@"type":@"number",@"minimum":@0.0001,@"maximum":@10000,
                          @"description":@"Side wall thickness in local metres. Leave a clear opening on both axes."},
                @"base":@{@"type":@"number",@"minimum":@0.0001,@"maximum":@10000,
                          @"description":@"Floor thickness in local metres, below the rim."},
                @"fill":@{@"type":@"number",@"minimum":@0.01,@"maximum":@0.99,
                          @"description":@"Fraction of the inside height filled with liquid."},
                @"liquid":integer(0,UINT_MAX,nil,@"Liquid material index. The instance selects a separate glass material. Both must be polished dielectrics without maps.")}),
            @"primitive":@{@"type":@"string",@"enum":@[@"sphere",@"disc"],
                           @"description":@"Analytic unit sphere or local XY disc. Use instead of a vertex mesh."},
            @"strands":record(@"counts points widths",@{
                @"counts":list(integer(2,Geometry::strandLimit+1,nil,@"Control point count for one open linear strand."),
                               @"Contiguous polylines. At most 1048576 segments per group."),
                @"points":list(vector(@"Local centre in metres."),@"Root to tip, in strand order. Adjacent centres at least 1e-7 m apart."),
                @"widths":list(@{@"type":@"number",@"minimum":@1e-7,@"maximum":@1e5},
                               @"Diameter in metres. One shared value or one per point. Linear taper with round ends."),
                @"ids":list(@{@"type":@"integer",@"minimum":@(INT32_MIN),@"maximum":@(INT32_MAX)},
                            @"One unique signed 32-bit ID per strand in this mesh. Does not reorder segments."),
                @"root_uvs":list(@{@"type":@"array",@"items":@{@"type":@"number",@"minimum":@-1e6,@"maximum":@1e6},
                                   @"minItems":@2,@"maxItems":@2},@"One constant st pair per strand for texture lookup."),
                @"width_scale":@{@"type":@"number",@"minimum":@0.01,@"maximum":@10,@"default":@1,
                                 @"description":@"Multiplier for every diameter in this shared strand group."}
            }),
            @"refinement":record(@"",@{
                @"levels":integer(0,7,@0,@"Maximum subdivision passes before displacement. Zero keeps original vertices."),
                @"scheme":option(@[@"linear",@"loop"],@"Linear edge midpoints or Loop subdivision with smoothed control points."),
                @"boundary":option(@[@"smooth",@"pin"],@"Loop only. Smooth open boundaries or keep their existing vertices fixed."),
                @"normals":option(@[@"auto",@"smooth",@"flat",@"preserve"],@"Shading normals after displacement. Auto recomputes smooth normals for Loop or displacement and preserves other inputs."),
                @"seams":option(@[@"reject",@"average"],@"Reject inconsistent corner offsets at a shared vertex or average them to keep the mesh closed."),
                @"strategy":option(@[@"uniform",@"adaptive"],@"Uniform per prototype or adaptive per shared edge. Adaptive requires linear, positive levels and a positive target. Any enabled target can request a split."),
                @"min_levels":integer(0,7,@0,@"Adaptive only. Uniform passes before testing targets. Cannot exceed levels. Raise to capture small features."),
                @"target_edge_pixels":@{@"type":@"number",@"minimum":@0,@"maximum":@65536,@"default":@0,
                    @"description":@"Adaptive only. Maximum projected pinhole edge length before displacement in output pixels. Zero disables."},
                @"target_displacement_error":@{@"type":@"number",@"minimum":@0,@"maximum":@1e6,@"default":@0,
                    @"description":@"Adaptive displaced meshes only. Midpoint and centroid offset residual in world metres. Sampled estimate, limited by levels. Zero disables."},
                @"target_edge_length":@{@"type":@"number",@"minimum":@0,@"maximum":@1e6,@"default":@0,
                    @"description":@"Metres before displacement, across all instances. Longest edge for uniform or per edge for adaptive. Zero disables."},
                @"max_displacement":@{@"type":@"number",@"minimum":@0,@"maximum":@1e6,@"default":@0,
                    @"description":@"Limit in world metres for each evaluated offset. Zero uses actual bounds. Exceeding the limit rejects the scene."}
            }),
            @"uv_sets":list(uv,@"Named face-varying coordinates."),@"normals":normals,
            @"vertices":meshArray(@{@"type":@"array",@"items":vector(@"Local position in metres."),@"minItems":@3},@"Float32 triples."),
            @"indices":meshArray(@{@"type":@"array",@"items":index,@"minItems":@3,@"description":@"Flat triples of local vertex indices."},@"UInt32 indices.")
        }) mutableCopy];
        mesh[@"oneOf"]=@[@{@"required":@[@"vertices",@"indices"],@"properties":@{@"primitive":@NO,@"strands":@NO,@"vessel":@NO}},
                           @{@"required":@[@"vessel"],@"maxProperties":@1},
                           @{@"required":@[@"primitive"],@"maxProperties":@1},
                           @{@"required":@[@"strands"],@"maxProperties":@1}];
        NSDictionary *instance=record(@"mesh material",@{
            @"label":displayName,@"group":folder,
            @"id":@{@"type":@"string",@"minLength":@1,@"maxLength":@128,
                    @"description":@"Unique shot identity. Use /instances/@ID for reorder-safe animation targets."},
            @"mesh":index,@"material":index,
            @"mask":integer(0,255,@255,@"Zero hides the whole instance. Any nonzero value enables its visibility controls."),
            @"visibility":record(@"",@{
                @"camera":@{@"type":@"boolean",@"default":@YES,@"description":@"Visible to the primary camera and geometry outputs."},
                @"shadow":@{@"type":@"boolean",@"default":@YES,@"description":@"Block sampled light and sky connections, including both direct-light sampling strategies."},
                @"secondary":@{@"type":@"boolean",@"default":@YES,@"description":@"Visible to bounced, volume and ideal specular rays. Required for camera-visible solid glass."}
            }),
            @"transform":@{@"type":@"array",@"minItems":@4,@"maxItems":@4,@"items":vector(@"Affine column."),
                           @"default":@[@[@1,@0,@0],@[@0,@1,@0],@[@0,@0,@1],@[@0,@0,@0]],
                           @"description":@"Three basis columns followed by translation in metres."}
        });
        NSDictionary *frame=@{@"type":@"integer",@"minimum":@(-1000000),@"maximum":@1000000,
                               @"description":@"Signed frame number, inclusive."};
        NSDictionary *time=@{@"type":@"number",@"minimum":@(-1000000),@"maximum":@1000000,
                              @"description":@"Frame time including fractional frames. Defaults to authored frame or start."};
        NSDictionary *stride=integer(1,2000000,@1,@"Distance between output frames.");
        NSDictionary *key=record(@"time value",@{@"time":time,@"value":@{@"description":@"A scalar, linear RGB, position, four affine columns or complete array of position or unit normal triples matching path."}});
        NSDictionary *track=record(@"path keys",@{
            @"path":@{@"type":@"string",@"description":@"Animated property. /camera/{pose,eye,focus,radius}, /instances/{index or @id}/{transform,mask}, /meshes/index/{vertices,normals/values} for fixed topology, /materials/index/{color,emission}, /light or /lights/index with center, emission, intensity or irradiance."},
            @"interpolation":option(@[@"linear",@"hold"],@"Translation and scale interpolate linearly, rotation by shortest arc. Masks require hold."),
            @"keys":@{@"type":@"array",@"minItems":@1,@"maxItems":@65536,@"items":key}});
        NSDictionary *offset=@{@"type":@"number",@"minimum":@(-10),@"maximum":@10,
                                 @"description":@"Offset from the playhead in frames."};
        NSDictionary *shutter=record(@"open close",@{@"open":offset,@"close":offset,
            @"slices":integer(1,256,@8,@"Whole-scene shutter strata, capped by spp. Fixed sampling only."),
            @"pattern":option(@[@"stratified",@"midpoint"],@"Seeded time jitter or fixed midpoint quadrature per stratum.")});
        auto column=[](NSDictionary *item,NSString *description) {
            return @{@"type":@"array",@"minItems":@1,@"maxItems":@1000000,
                     @"description":description,@"items":item};
        };
        NSDictionary *prototype=record(@"mesh material",@{@"mesh":index,@"material":index,
            @"basis":@{@"type":@"array",@"minItems":@3,@"maxItems":@3,@"items":vector(@"Local basis column. Identity by default.")}});
        NSDictionary *points=record(@"prototypes ids indices positions radii",@{
            @"prototypes":@{@"type":@"array",@"minItems":@1,@"maxItems":@65536,@"items":prototype},
            @"origin":time,
            @"ids":column(index,@"Unique uint32 IDs. Ascending ID order defines geometry slots after explicit instances."),
            @"indices":column(index,@"Prototype index per point."),
            @"positions":column(vector(@"World metres."),@"Positions at origin, which defaults to the first frame."),
            @"radii":column(@{@"type":@"number",@"minimum":@1.e-12,@"maximum":@1.e10},@"Uniform scale for a unit-radius prototype, in metres."),
            @"velocities":column(vector(@"Metres per second."),@"Linear world velocities. Default zero."),
            @"angular_velocities":column(vector(@"Radians per second."),@"World angular velocities. Default zero."),
            @"orientations":column(@{@"type":@"array",@"minItems":@4,@"maxItems":@4,@"items":@{@"type":@"number"}},
                                    @"Unit XYZW orientations at origin. Default identity."),
            @"births":column(time,@"Inclusive birth times in frames. Default always born."),
            @"deaths":column(time,@"Exclusive death times in frames. Default no death.")});
        NSDictionary *speed=@{@"type":@"array",@"minItems":@3,@"maxItems":@3,
            @"items":@{@"type":@"number",@"minimum":@(-1000000),@"maximum":@1000000}};
        NSDictionary *sample=record(@"time",@{
            @"temperatures":thermal[@"properties"][@"values"],
            @"radiance":thermal[@"properties"][@"radiance"],
            @"vectors":@{@"type":@"array",@"items":speed,@"minItems":@1,@"maxItems":@262144,
                @"description":@"This key's local velocities in m/s in place of the base field. Requires velocity."},
            @"time":@{@"type":@"number",@"minimum":@(-1000000),@"maximum":@1000000,
                      @"description":@"Frame time, strictly increasing. Endpoint samples hold beyond the keys."},
            @"offset":@{@"type":@"array",@"minItems":@3,@"maxItems":@3,@"default":@[@0,@0,@0],
                        @"items":@{@"type":@"integer",@"minimum":@(-64),@"maximum":@64},
                        @"description":@"Whole cells along local X, Y, Z. Clip at the box and fill vacated cells with zero."},
            @"weight":@{@"type":@"number",@"minimum":@0,@"maximum":@1,@"default":@1,
                        @"description":@"Fraction of density retained before interpolation. The profile scale applies afterwards."},
            @"values":density[@"properties"][@"values"]});
        NSMutableDictionary *wind=[speed mutableCopy];
        wind[@"default"]=@[@0,@0,@0];
        wind[@"description"]=@"Uniform XYZ velocity in metres per second along local box axes.";
        NSDictionary *fogKeys=record(@"keys",@{
            @"temperature_transport":option(@[@"fixed",@"follow"],@"Follow moves per-cell heat with the flow and mixes linear emission by mass or, for independent sources, by volume. Requires temperature.values on the gridded region. Optional temperatures and radiance per key."),
            @"velocity":record(@"",@{
                @"vector":wind,
                @"scale":@{@"type":@"number",@"default":@1,@"minimum":@(-100),@"maximum":@100,
                    @"description":@"Signed multiplier on vector plus vectors. Zero restores fixed cells."},
                @"vectors":@{@"type":@"array",@"items":speed,@"minItems":@1,@"maxItems":@262144,
                    @"description":@"Optional extra XYZ metres per second per source cell, X fastest. Move each key to shutter time before mixing. Empty inflow, discard exits. Unscaled density after transport must not exceed 16."}}),
            @"interpolation":option(@[@"linear",@"hold"],@"Blend matching cell densities at each shutter time or hold the preceding key."),
            @"keys":@{@"type":@"array",@"minItems":@1,@"maxItems":@256,@"items":sample,
                      @"description":@"Each key uses the base field or replaces its values for a custom profile. Fixed resolution, at most 4194304 cells across keys."}});
        NSMutableDictionary *pairedKeys=[record(@"",@{@"first":fogKeys,@"second":fogKeys}) mutableCopy];
        pairedKeys[@"minProperties"]=@1;
        pairedKeys[@"description"]=@"Two grids only. First targets medium.density and second targets medium.second.density. Omit a track to keep that grid fixed. Share one shutter and at most 4194304 key cells. Cannot combine with animation.density.";
        NSMutableDictionary *singleKeys=[fogKeys mutableCopy];
        singleKeys[@"description"]=@"Targets the only density grid, including one on medium.second. With two grids use density_pair.";
        NSDictionary *waveTerm=record(@"kx kz amplitude cycles",@{
            @"kx":@{@"type":@"number",@"minimum":@(-1000),@"maximum":@1000,
                @"description":@"Spatial phase change in radians per local metre along X."},
            @"kz":@{@"type":@"number",@"minimum":@(-1000),@"maximum":@1000,
                @"description":@"Spatial phase change in radians per local metre along Z."},
            @"amplitude":@{@"type":@"number",@"minimum":@0,@"maximum":@10,
                @"description":@"Peak height in local metres before scale."},
            @"cycles":@{@"type":@"integer",@"minimum":@(-1024),@"maximum":@1024,
                @"description":@"Signed turns added per period. Zero holds this component."},
            @"phase":@{@"type":@"number",@"minimum":@(-1000),@"maximum":@1000,@"default":@0,
                @"description":@"Initial phase in radians at local X and Z zero, on the start frame."}});
        NSDictionary *waves=record(@"mesh period terms",@{
            @"mesh":integer(0,1000000,nil,@"Zero-based index of one flat, upward-facing XZ mesh with no normals or refinement. All instances share the deformation."),
            @"period":integer(1,1000000,nil,@"Frames per loop, measured from animation.start. Continuous across shutter samples."),
            @"scale":@{@"type":@"number",@"minimum":@0,@"maximum":@10,@"default":@1,
                @"description":@"Multiply all amplitudes. Zero restores the flat sheet."},
            @"reverse":@{@"type":@"boolean",@"default":@NO,@"description":@"Reverse every phase velocity around the start frame."},
            @"terms":@{@"type":@"array",@"items":waveTerm,@"minItems":@1,@"maxItems":@8,
                @"description":@"Sum of sines on local XZ. Use a fine grid. Positions and smooth normals are sampled at vertices. This is prescribed motion, without fluid simulation."}});
        NSDictionary *animation=record(@"start end tracks",@{
            @"waves":waves,
            @"density":singleKeys,@"density_pair":pairedKeys,
            @"start":frame,@"end":frame,@"step":stride,@"frame":time,@"shutter":shutter,@"points":points,
            @"fps":@{@"type":@"array",@"minItems":@2,@"maxItems":@2,@"default":@[@24,@1],
                     @"items":integer(1,1000000,nil,@"Frame rate numerator then denominator.")},
            @"tracks":@{@"type":@"array",@"maxItems":@65536,@"items":track}});
        NSDictionary *snapshot=record(@"version width height camera materials meshes instances",@{
            @"animation":animation,
            @"version":@{@"const":@1},
            @"width":integer(1,16384,nil,@"Authored film width in pixels."),
            @"height":integer(1,16384,nil,@"Authored film height in pixels."),
            @"textures":list(texture,@"Self-contained texture images."),
            @"camera":camera,@"light":light,@"lights":@{@"type":@"array",@"minItems":@1,@"maxItems":@64,@"items":light},
            @"environment":environment,@"medium":medium,@"materials":@{@"type":@"array",@"minItems":@1,@"items":material},
            @"meshes":@{@"type":@"array",@"minItems":@1,@"items":mesh},
            @"instances":@{@"type":@"array",@"minItems":@1,@"items":instance}
        });
        NSMutableDictionary *schema=[snapshot mutableCopy];
        schema[@"anyOf"]=@[@{@"required":@[@"light"]},@{@"required":@[@"lights"]},@{@"required":@[@"environment"]},
            @{@"properties":@{@"materials":@{@"contains":@{@"required":@[@"emission"]}}}}];
        schema[@"not"]=@{@"required":@[@"light",@"lights"]};
        NSMutableDictionary *result=[@{@"version":@1,@"render":render,@"snapshot":schema,@"max_pixels":@33554432,@"max_scene_bytes":@(snapshotBytes)} mutableCopy];
        result[@"usd_export_options"]=@{
            @"animated":@{@"type":@"boolean",@"default":@NO,
                @"description":@"Write the whole shot with time samples. USDA, USDC and USDZ only. Omit time."}};
        result[@"usd_export_formats"]=@[@"usda",@"usdc",@"usdz"];
        result[@"export_scene"]=@{
            @"format":@{@"type":@"string",@"enum":@[@"glb",@"gltf",@"obj",@"ply",@"stl"],@"default":@"glb",
                        @"description":@"GLB, glTF, OBJ with MTL, binary PLY or STL. USDA, USDC and USDZ require a USD helper."},
            @"units":@{@"type":@"string",@"enum":@[@"m",@"cm",@"mm",@"in",@"ft"],
                       @"description":@"PLY and STL only. Default metres for PLY, millimetres for STL."},
            @"up_axis":@{@"type":@"string",@"enum":@[@"y",@"z"],
                         @"description":@"PLY and STL only. Default Y up for PLY, Z up for STL."},
            @"dry_run":@{@"type":@"boolean",@"default":@YES,@"description":@"Inspect the export plan without publishing files."},
            @"allow_lossy":@{@"type":@"boolean",@"default":@NO,@"description":@"Accept listed approximations. Blocked features still prevent export."},
            @"time":time};
        result[@"sequence"]=@{@"time":time,@"shutter":shutter,@"start":frame,@"end":frame,@"step":stride,
            @"retries":integer(0,3,@0,@"Additional attempts per failed frame. Successful frames are never replaced."),
            @"keep_going":@{@"type":@"boolean",@"default":@NO,
                @"description":@"Continue past failed frames until 32 fail. Integrity failures always stop the run."},
            @"limit":integer(1,100000,nil,@"Pause after this many newly completed frames. Omit for the full range.")};
        result[@"export_movie"]=@{
            @"codec":option(@[@"h264",@"prores422",@"prores4444"],@"H.264 MP4 or Apple ProRes 422 or 4444 MOV. SDR, opaque, no audio."),
            @"timing":option(@[@"timeline",@"consecutive"],@"Hold each image to the next source frame, including the final tick, or show each once."),
            @"fps_num":integer(1,1000000,nil,@"Playback numerator. Supply both rate fields or omit both to inherit the shot."),
            @"fps_den":integer(1,1000000,nil,@"Playback denominator. The rate must be 1 to 120 fps."),
            @"dry_run":@{@"type":@"boolean",@"default":@YES,@"description":@"Verify every frame and report exact timing without writing."}};
        result[@"export_sequence"]=@{
            @"template":@{@"type":@"string",@"maxLength":@96,@"default":@"frame.{frame}",
                          @"description":@"One {frame} token. Use ASCII letters, numbers, dot, dash, spaces and underscores. Extension is appended."},
            @"padding":integer(1,8,@4,@"Minimum digits, excluding the sign."),
            @"first_number":@{@"type":@"integer",@"minimum":@(-1000000),@"maximum":@1000000,
                              @"description":@"Omit to preserve source frames. Set the first output number for consecutive numbering."},
            @"format":option(@[@"png",@"tiff",@"exr",@"rgba"],@"Copy saved PNG, EXR or raw RGBA. TIFF encodes stored linear RGBA as float32 RGB."),
            @"dry_run":@{@"type":@"boolean",@"default":@YES,@"description":@"Verify the complete range and preview filenames without writing."}};
        result[@"contact_sheet"]=@{@"page":integer(1,8334,@1,@"One-based page of 12 frames in sequence order. Missing frames are marked.")};
        result[@"comparison"]=@{
            @"region":@{@"type":@"array",@"items":integer(0,16384,nil,@"Pixel coordinate or extent"),
                         @"minItems":@4,@"maxItems":@4,
                         @"description":@"Optional top-left X, Y, width, height. Defaults to the full film. Extents must be positive."},
            @"metrics":@"Linear RGB RMSE, per-channel RMSE and signed candidate minus reference bias, different pixel count, maximum absolute error with location and relative L2. For a black reference, relative L2 is zero for a match or null otherwise."};
        // Frame-specific controls stay out of portable presets and sequences.
        result[@"render_region"]=@{
            @"region":@{@"type":@"array",@"items":integer(0,16384,nil,@"Final film coordinate or extent"),
                        @"minItems":@4,@"maxItems":@4,
                        @"description":@"Top-left X, Y, width and height in final pixels. Omit to render the whole frame."},
            @"region_scale":@{@"type":@"integer",@"minimum":@1,@"maximum":@4,@"enum":@[@1,@2,@4],@"default":@1,
                              @"description":@"Detail multiplier for a region. Full projection limited to 16384 pixels per axis. Use spp and noise_permille to refine quality."}};
        result[@"performance"]=@{
            @"wave_stats":@"Active animation.waves at the playhead. Zero-based mesh, vertex and triangle counts, period in frames, signed direction via reverse, amplitude scale, complete terms, wrapped loop fraction and sampled Y extent in local metres.",
            @"medium_stats":@"For pairs, overlap and eye_region (0 clear, 1 first, 2 second, 3 both contributing). Playhead fog shape, extinction, albedo, g and eye_in_fog at the camera centre. A convex_mesh adds boundary triangle and vertex counts and mirror. Both local shapes add rotation in XYZ degrees, enclosing world lower and upper bounds in metres, absorption, scattering, emission, total_extinction and total_scattering per unit density in RGB. Density reports profile, scale, resolution, active cells, dense bytes, requested storage, selected layout, render_bytes, active_tiles, tile_count and the value at the eye. Animated density adds motion with frame, lower, upper, mix, interpolation, keys and key_bytes. Optional motion.velocity reports vector, scale, vector_count, vector_bytes, lower_seconds, upper_seconds, lower_shift, upper_shift (uniform cells), source_sum and escaped_sum before global density scale. Temperature reports mode, response (blackbody, ramp or baked), stop count, strength, active kelvin range, hottest source RGB and extra render bytes. Supported glass displaces the fog.",
            @"interior_stats":@"At playhead for visible native glass, containment lists one-based instance and material IDs, shape, inside_ior, outside_ior, outside_instance and camera_instance at the eye (0 means air). sampled_origin flags per-ray tests. Vessel mode gives the three oriented patches, local liquid level and one-based camera_material. Isolated mode gives a reason for assuming air.",
            @"point_stats":@"At playhead, count includes inactive slots. active counts live points. first_instance is the first one-based pick ID. point_bytes covers native point records only.",
            @"load_ms":@"Wall time to decode and validate the scene.",
            @"setup_ms":@"Wall time to construct the renderer and prepare geometry, resources and output staging.",
            @"integration_ms":@"Wall time for progressive passes, including first-use pipelines, waits and checks.",
            @"resolve_ms":@"Wall time for readback, validation, optional geometry and statistics.",
            @"write_ms":@"Wall time for image and raw output before metadata and publication.",
            @"metal":@{
                @"units":@"Shader setup and acceleration_wall_ms use host wall time. Other timings use GPU command timestamps. All times in ms within the render. Memory in bytes.",
                @"shaders":@{
                    @"library_ms":@"Wall time for source reads and Metal library creation on cache misses.",
                    @"libraries":@"Number of Metal libraries created for this frame.",
                    @"pipeline_ms":@"Wall time for function selection, specialization and compute pipeline creation on cache misses.",
                    @"pipelines":@"Number of compute pipelines created for this frame."},
                @"acceleration_ms":@"Build commands only. Zero on cache reuse.",
                @"acceleration_wall_ms":@"Wall time for validation, uploads, acceleration structure builds and waits. Includes acceleration_ms. Zero on reuse.",
                @"acceleration_commands":@"Completed acceleration command buffers including the final instance build. Zero on reuse.",
                @"acceleration_reused":@"Reused acceleration structures and static geometry.",
                @"meshes_reused":@"Reused mesh buffers and bottom-level structures. When acceleration_reused is false only instances were rebuilt.",
                @"acceleration_bytes":@"Resident acceleration structures.",
                @"scratch_peak_bytes":@"Largest build scratch allocation in this render.",
                @"texel_bytes":@"Texture atlas payload including all mip levels.",
                @"displacement_ms":@"Final device displacement passes.",
                @"displacement_commands":@"Count of displacement command buffers.",
                @"beauty_ms":@"Integration including pilot and compaction work.",
                @"beauty_commands":@"Count of integration command buffers.",
                @"geometry_ms":@"Independent pixel-centre geometry pass.",
                @"geometry_commands":@"Count of geometry command buffers.",
                @"mapped":@"Base Metal pipeline with sample tracking. Reports anisotropic and glass_footprints.",
                @"layered":@"Only on layered Metal renders. Pipeline switches for procedural, anisotropic and glass_footprints."}};
#ifdef MOTE_PBR
        schema[@"anyOf"]=[schema[@"anyOf"] arrayByAddingObject:@{@"properties":@{@"materials":@{@"contains":@{@"properties":@{@"kind":@{@"const":@"open_pbr_surface"}}}}}}];
        result[@"openpbr"]=@{@"displacement":graph[@"displacement"],@"definition":@"1.1.2",@"bsdf":@"1.1.1",@"sockets":sockets,@"patterns":pbrPatterns(),
                             @"noise_coordinate_limits":@{@"cell":@16777216,@"other":@10000},
                             @"texture_derivatives":@{@"depth":@"primary",@"secondary":@"Ideal native dielectric chains with flat or interpolated normals. Active normal maps and rough events stop propagation.",
                               @"enabled":@"Mipmapped image and height reads",
                               @"nonlinear":@[@"add",@"subtract",@"multiply",@"divide",@"dotproduct",@"crossproduct",
                                 @"mix",@"power",@"sin",@"cos",@"exp",@"absval",@"fract",@"sqrt",@"magnitude",@"normalize",@"atan2",
                                 @"tan",@"asin",@"acos",@"ln",@"rotate2d",@"remap",@"contrast",@"invert",@"extract",@"combine2",
                                 @"combine3",@"convert",@"texcoord",@"constant",@"min",@"max",@"clamp",@"smoothstep",@"modulo",
                                 @"ifgreater",@"ifgreatereq",@"ifequal",@"floor",@"ceil",@"round",@"sign",@"step",@"ramplr",@"ramptb",
                                 @"ramp4",@"inside",@"outside",@"screen",@"difference",@"luminance",@"gamma"],
                               @"limits":@"Varying powers use the positive base domain. Remap and smoothstep accept varying bounds. Piecewise derivatives follow the active branch. Quantizers have zero local slope. Singular reciprocals return zero. Unsupported chains use the mesh footprint."},
                             @"looks":@{@"default_geometry":@"/instances/i{index}",@"max_instances":@128,
                                        @"max_terminals":@64,@"overlap":@"reject",@"unmatched":@"preserve",
                                        @"assignment_order":@[@"reject",@"materialx"],
                                        @"visibility":@[@"camera",@"shadow",@"secondary"],@"viewer_filters":@NO,@"visibility_only_export":@YES,@"max_variant_selections":@32,
                                        @"inheritance":@"deepest path, then child look",@"group_selection":@"explicit default",
                                        @"variants":@"Shader literals and compound graph tokens scoped by category and NodeDef. Look, then requested selections, then material assignment.",
                                        @"filename_tokens":@{@"types":@[@"string",@"integer"],@"max_characters":@128,
                                             @"interface":@"[name]",@"geometry":@"<name>",@"binding":@"node@resolved_label",
                                             @"geometry_sources":@[@"tokendefault",@"geominfo"],@"read_files":@NO,
                                             @"variant_scope":@[@"node",@"nodedef"],@"precedence":@"Last matching variant per shader"}},
                             @"max_registers":@64,@"max_live_values":@63,@"max_nodes":@256,@"backends":@[@"cpu",@"metal"]};
#endif
        // Store every render control except an optional film-size pair. Presets
        // never carry a scene, output path, deployment-specific tool or job ID.
        auto profile=[&](NSString *name,int samples,int noise) {
            auto values=[NSMutableDictionary dictionary];
            for (NSString *k in render) if (render[k][@"default"]) values[k]=render[k][@"default"];
            values[@"format"]=@"all"; values[@"aovs"]=@"geometry";
            values[@"spp"]=@(samples); values[@"noise_permille"]=@(noise);
            return @{@"version":@1,@"name":name,@"settings":values};
        };
        auto required=[NSMutableArray array];
        for (NSString *k in render) if (render[k][@"default"] &&
            ![@[@"hit_order",@"seed_mode",@"filter",@"filter_radius"] containsObject:k]) [required addObject:k];
        [required sortUsingSelector:@selector(compare:)];
        auto nameSpec=@{@"type":@"string",@"minLength":@1,@"maxLength":@64,
                        @"description":@"Preset name. No surrounding spaces or control characters."};
        result[@"preset"]=@{
            @"version":@1,@"max_bytes":@16384,@"max_saved":@64,
            @"document":record(@"version name settings",@{@"version":@{@"const":@1},@"name":nameSpec,
                @"settings":record([required componentsJoinedByString:@" "],render)}),
            @"builtins":@[profile(@"Draft",8,0),profile(@"Balanced",128,0),
                          profile(@"Adaptive",512,35),profile(@"Final",1024,0)],
            @"resolution":@"Omit both width and height to keep the scene size. Supply both to override it.",
            @"precedence":@"Explicit job options override a preset. A preset replaces all other job defaults.",
#ifdef MOTE_EXR
            @"auxiliary_images":@YES
#else
            @"auxiliary_images":@NO
#endif
        };
        result[@"import_scene"]=@{
            @"camera":integer(0,4096,@0,@"Zero selects the active or first perspective camera, or a fitted view. Positive indices select named cameras."),
            @"view":option(@[@"camera",@"fit"],@"Use a scene camera or frame the entire model."),
            @"normals":option(@[@"source",@"flat"],@"Use evaluated split and smooth corner normals, or force geometric face normals."),
            @"enclosure":option(@[@"keep",@"hide"],@"Keep or hide FBX box meshes enclosing this camera. A volume boundary may have become an opaque box."),
            @"lighting":option(@[@"preview",@"source",@"daylight"],@"Soft inspection light, supported source lighting, or an outdoor sun and sky for inspection."),
            @"shading":option(@[@"mapped",@"solid",@"clay",
#ifdef MOTE_PBR
                @"openpbr"
#endif
            ],@"Use source images and UV charts, material constants, neutral clay, or available OpenPBR approximations.")
        };
        result[@"import_3ds"]=@{
            @"units":option(@[@"m",@"cm",@"mm",@"in",@"ft"],@"Metres, centimetres, millimetres, inches or feet per source unit."),
            @"scale_mode":option(@[@"multiply",@"divide",@"ignore"],@"Multiply by the file master scale, divide by it, or ignore it. Check the resulting dimensions."),
            @"up_axis":option(@[@"z",@"y"],@"Rotate Z-up to Y-up or retain Y-up."),
            @"coordinates":option(@[@"world",@"local"],@"World vertices preserve the editor pose. Local vertices apply the object matrix once."),
            @"textures":option(@[@"relative",@"ignore"],@"Resolve contained relative diffuse PNGs or ignore all maps."),
            @"view":option(@[@"perspective",@"front",@"top"],@"Frame the mesh bounds from a three-quarter, front or overhead direction.")
        };
        auto commonImport=[&]() -> NSMutableDictionary * {
            return [@{@"units":result[@"import_3ds"][@"units"],
                      @"up_axis":option(@[@"y",@"z"],@"Keep Y up or rotate Z up to Y up."),
                      @"textures":option(@[@"relative",@"ignore"],@"Resolve embedded or contained local colour maps, or use solid colours."),
                      @"view":result[@"import_3ds"][@"view"]} mutableCopy];
        };
        auto ply=commonImport();
        [ply removeObjectForKey:@"textures"];
        ply[@"normals"]=option(@[@"authored",@"smooth",@"flat"],@"Use PLY vertex normals if present, smooth shared vertices or keep flat faces.");
        result[@"import_ply"]=ply;
        result[@"import_stl"]=@{
            @"units":option(@[@"mm",@"m",@"cm",@"in",@"ft"],@"STL has no standard unit. Default to millimetres."),
            @"up_axis":result[@"import_3ds"][@"up_axis"],
            @"view":result[@"import_3ds"][@"view"],
            @"normals":option(@[@"flat",@"smooth"],@"Use triangle winding or smooth across exactly coincident vertices.")
        };
        auto vdb=commonImport();
        [vdb removeObjectForKey:@"textures"];
        vdb[@"grid"]=@{@"type":@"string",@"minLength":@1,@"maxLength":@128,@"default":@"density",
                      @"description":@"Exact name of a float or double scalar field to interpret as density."};
        vdb[@"sampling"]=option(@[@"fit",@"exact"],@"Fit averages axes above 64 cells. Exact rejects reduction. Source limit 256 per axis.");
        for (NSString *name in @[@"temperature_grid",@"flame_grid",@"velocity_grid"])
            vdb[name]=@{@"type":@"string",@"minLength":@1,@"maxLength":@128,@"description":
                [name isEqual:@"temperature_grid"]?@"Optional scalar heat channel on the density transform. Zero stays dark.":
                [name isEqual:@"flame_grid"]?@"Optional scalar emission mask from 0 to 1. Multiplies linear light before reduction.":
                @"Optional centred or staggered XYZ velocity grid on the density transform. Samples are velocities per second."};
        vdb[@"flame_kelvin"]=integer(1000,12000,@3000,@"Flame temperature in K when no temperature grid is selected.");
        vdb[@"temperature_mode"]=option(@[@"kelvin",@"normalized"],@"Read Kelvin directly or map positive 0–1 values between two temperatures.");
        vdb[@"kelvin_min"]=integer(1000,12000,@1200,@"Low endpoint in normalized mode.");
        vdb[@"kelvin_max"]=integer(1000,12000,@3200,@"High endpoint in normalized mode.");
        vdb[@"strength"]=thermal[@"properties"][@"strength"];
        vdb[@"weighting"]=option(@[@"density",@"independent"],@"Density weights light by smoke. Independent preserves light outside smoke and includes selected scalar bounds. Requires temperature or flame. Fit rejects different velocities in one emitting cell.");
        vdb[@"velocity_layout"]=option(@[@"auto",@"centered",@"staggered"],@"Auto follows the grid class per file. Staggered averages opposite faces at each cell centre. Override only for mislabelled vectors.");
        vdb[@"velocity_units"]=option(@[@"world",@"index"],@"World uses the file's length unit per second. Index uses source voxels per second.");
        vdb[@"velocity_scale"]=fogKeys[@"properties"][@"velocity"][@"properties"][@"scale"];
        vdb[@"start_frame"]=@{@"type":@"integer",@"minimum":@(-1000000),@"maximum":@1000000,@"default":@1,
            @"description":@"Timeline frame of the first file."};
        vdb[@"frame_step"]=integer(1,10000,@1,@"Frames between consecutive files. Intermediate frames remain renderable.");
        vdb[@"duration"]=integer(1,10000,@25,@"Total frames for a single velocity sample, including its first frame.");
        vdb[@"interpolation"]=fogKeys[@"properties"][@"interpolation"];
        result[@"import_vdb"]=vdb;
        auto abc=commonImport();
        [abc removeObjectForKey:@"textures"];
        abc[@"mode"]=option(@[@"pose",@"animation"],@"One static pose or an entire constant-topology polygon cache. Seconds select the initial playhead.");
        abc[@"fps"]=option(@[@"24",@"25",@"30",@"48",@"50",@"60",@"24000/1001",@"30000/1001",@"60000/1001"],
                           @"Timeline frames per second in animation mode. The first sample is frame 1. Cache times stay in seconds.");
        abc[@"seconds"]=@{@"type":@"number",@"minimum":@(-1000000),@"maximum":@1000000,
                         @"description":@"Cache time in seconds. Omit for the first animated sample. Static geometry has time zero."};
        abc[@"normals"]=option(@[@"authored",@"flat"],@"Use source normals where available or use face normals.");
        vdb[@"fps"]=option(abc[@"fps"][@"enum"],@"Timeline rate for a sequence or single velocity sample.");
        result[@"import_abc"]=abc;
        auto obj=commonImport();
        obj[@"normals"]=option(@[@"authored",@"smooth",@"flat"],@"Use explicit normals and smoothing groups, smooth all shared vertices or use face normals.");
        obj[@"colour_space"]=option(@[@"linear",@"srgb"],@"Treat MTL Kd values as linear RGB or decode them from sRGB. Colour maps use sRGB.");
        result[@"import_obj"]=obj;
        auto gltf=commonImport();
        gltf[@"uv_transform"]=option(@[@"source",@"identity"],@"Use KHR_texture_transform per map or inspect the selected UV set before placement.");
        gltf[@"view"]=option(@[@"perspective",@"front",@"top",@"camera"],@"Use a fitted view or a perspective camera from the scene.");
        gltf[@"camera"]=integer(0,4096,@0,@"With view camera, zero uses the first perspective pose. Select a numbered entry from report.cameras. Fitted views require zero.");
        gltf[@"shading"]=option(@[
#ifdef MOTE_PBR
            @"openpbr",
#endif
            @"native",@"diffuse"],@"Map metallic and roughness to OpenPBR when built, approximate with native endpoints, or force diffuse.");
        result[@"import_gltf"]=gltf;
        auto real=[](double lo,double hi,double initial,NSString *description) {
            return @{@"type":@"number",@"minimum":@(lo),@"maximum":@(hi),@"default":@(initial),@"description":description};
        };
        result[@"finish"]=@{
            @"view":option(@[@"agx",@"standard",@"neutral"],@"Blender OCIO view on the sRGB display. Only affects the PNG."),
            @"exposure":real(-10,10,0,@"Display exposure in stops before the view. Does not change the linear film."),
            @"denoise":option(@[@"off",@"metal",@"cpu"],@"Optional Open Image Denoise colour-only HDR filter in linear light."),
            @"mix":integer(0,100,@100,@"Percent denoised colour mixed into the linear output. Inactive with denoising off.")
        };
        result[@"strand"]=@{
            @"instance":integer(1,UINT_MAX,nil,@"One-based instance ID from the geometry pass."),
            @"primitive":integer(1,Geometry::strandLimit,nil,@"One-based segment ID from the geometry pass.")
        };
        result[@"navigate"]=@{
            @"frame":option(@[@"keep",@"scene",@"selection"],@"Keep the lens and pivot, or fit visible bounds and reset film shift."),
            @"target":integer(0,UINT_MAX,nil,@"Zero-based instance index, required only with selection."),
            @"yaw":real(-360,360,0,@"Orbit degrees around the camera up axis."),
            @"pitch":real(-180,180,0,@"Orbit degrees around the rotated right axis."),
            @"pan_x":real(-10,10,0,@"Horizontal translation in frame widths at the pivot."),
            @"pan_y":real(-10,10,0,@"Vertical translation in frame heights at the pivot."),
            @"dolly":real(.01,100,1,@"Distance multiplier. Values below one move closer.")
        };
        result[@"static_shared_triangle_limit"]=@(Refinement::sharedTriangleLimit);
        result[@"refinement_limits"]=@{@"triangles":@(Refinement::faceLimit),@"instanced_triangles":@(Refinement::instanceLimit),
            @"probe_points":@(Refinement::probeLimit),@"source_vertices":@(Refinement::vertexLimit),@"attribute_triangles":@(Refinement::attributeLimit)};
        return result;
    }();
    return registry;
}
// Merge the kind-specific IOR default into the shared scalar ranges.
inline NSDictionary *hairControls() {
    static NSDictionary *const fields=[]() -> NSDictionary * {
        NSDictionary *item=controls()[@"snapshot"][@"properties"][@"materials"][@"items"];
        NSMutableDictionary *spec=[item[@"properties"] mutableCopy];
        for (NSDictionary *variant in item[@"oneOf"]) {
            NSDictionary *params=variant[@"properties"];
            if ([params[@"kind"][@"const"] isEqual:@"hair"]) {
                NSMutableDictionary *ior=[spec[@"ior"] mutableCopy];
                ior[@"default"]=params[@"ior"][@"default"];
                spec[@"ior"]=ior;
            }
        }
        return spec;
    }();
    return fields;
}
}
