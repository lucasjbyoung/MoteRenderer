// Optional motion benchmark. Compare the same surface, ray samples and
// outputs, including areas that the boat or shore hide in a beauty render.
namespace film {
constexpr uint width=192,height=84,pixels=width*height;

struct Score {
    std::vector<double3> opening,previous;
    double position=0,peak=0,direction=0,change=0;
    unsigned long count=0,large=0,retried=0;
    uint longest=0;
    void frame(const Experiment &e,const std::vector<WaveResult> &hits) {
        std::vector<double3> error;
        for (uint i=0;i<pixels;i++) {
            auto h=hits[i];
            auto ref=e.truth[i];
            if (h.status!=WaveHit || !(ref.t>0 && std::isfinite(h.t))) {
                fprintf(stderr,"Frame %lu pixel %u,%u status %u steps %u t %.10g expected %.10g\n",
                        count/pixels+1,400+i%width,252+i/width,h.status,h.steps,h.t,ref.t);
                check(false,"Missing lake contact");
            }
            double dt=h.t-ref.t;
            retried+=h.retries!=0;
            longest=std::max(longest,h.retries);
            position+=dt*dt;
            peak=std::max(peak,std::abs(dt));
            large+=std::abs(dt)>.1;
            auto r=e.rays[i].direction;
            auto d=simd_normalize(double3{r.x,r.y,r.z});
            auto reflected=[&](double3 n) {return d-2*dot(n,d)*n;};
            auto n=double3{h.nx,h.ny,h.nz};
            check(std::abs(length(n)-1)<1.e-6,"Invalid film normal");
            auto diff=reflected(simd_normalize(n))-reflected(ref.normal);
            direction+=length_squared(diff);
            if (previous.size()) change+=length_squared(diff-previous[i]);
            error.push_back(diff);
            ++count;
        }
        if (opening.empty()) opening=error;
        previous=std::move(error);
    }
    void report(const char *name) {
        for (uint i=0;i<pixels;i++) change+=length_squared(opening[i]-previous[i]);
        printf("%s samples %lu depth mm RMS %.6g max %.6g over 100 mm %lu reflection RMS %.8g temporal RMS %.8g\n",
               name,count,1e3*std::sqrt(position/count),1e3*peak,large,
               std::sqrt(direction/count),std::sqrt(change/count));
        printf("%s retries %lu longest %u\n",name,retried,longest);
    }
};

// Reconstruct the Breeze grid rather than exporting a stage. Quantize the
// spatial coefficients once for both representations and the reference.
static Geometry lakeGrid() {
    std::vector<float3> points;
    std::vector<uint> indices;
    const double end=1.5*std::exp(291*.015);
    for (uint j=0;j<=1024;j++) {
        double lo=1.5,hi=end;
        for (int k=0;k<40;k++) {
            double d=.5*(lo+hi);
            double t=.15*std::log(d/1.5)/(291*.015)+.85*(d-1.5)/(end-1.5);
            if (t<j/1024.) lo=d;
            else hi=d;
        }
        double d=.5*(lo+hi);
        for (int i=0;i<=252;i++) {
            points.push_back(vec((i-126)*d*.0059,0,-d));
            if (i==252 || j==1024) continue;
            uint a=j*253+i,b=a+253;
            indices.insert(indices.end(),{a,a+1,b,b,a+1,b+1});
        }
    }
    Geometry g;
    g.add(points,indices);
    g.instances={identity()};
    return g;
}

// Measure temporal sampling separately from error in the surface. A
// direction detector with a narrow, smooth response has no sampling noise.
// It deliberately ignores visibility, Fresnel, and all secondary bounces.
static void shutter(Device &dev,Pipeline pipe) {
    constexpr int samples[]={1,4,16,64,128};
    double square[4]={};
    uint count=0;
    for (int frame=0;frame<96;frame++) { @autoreleasepool {
        Experiment e;
        for (int n:samples) for (int k=0;k<n;k++)
            e.add(lake(frame-.5+(k+.5)/n));
        for (uint y=262;y<336;y+=21) for (uint x=408;x<592;x+=16) {
            for (uint f=0;f<1+4+16;f++) e.rays.push_back(camera(x,y,f));
        }
        e.run(dev,pipe,false);
        size_t cursor=0;
        while (cursor<e.rays.size()) {
            WaveRay r=e.rays[cursor];
            auto d=simd_normalize(double3{r.direction.x,r.direction.y,r.direction.z});
            double signal[5]={};
            uint f=0;
            for (int level=0;level<5;level++) {
                int n=samples[level];
                for (int k=0;k<n;k++,f++) {
                    auto ref=Profile(r,e.fields[f]).first();
                    check(ref.t>0,"No shutter reference contact");
                    double3 normal=ref.normal;
                    if (n<=16) {
                        for (auto h:{e.cpu[cursor],e.gpu[cursor]})
                            check(h.status==WaveHit && std::abs(h.t-ref.t)<.000025 &&
                                  length(double3{h.nx,h.ny,h.nz}-normal)<3.e-5,"Shutter contact error");
                        auto h=e.gpu[cursor++];
                        normal=simd_normalize(double3{h.nx,h.ny,h.nz});
                    }
                    double y=d.y-2*dot(d,normal)*normal.y;
                    double u=(y-.05)/.01;
                    signal[level]+=std::exp(-.5*u*u)/n;
                }
            }
            for (int j=0;j<4;j++) {
                double diff=signal[j]-signal[4];
                square[j]+=diff*diff;
            }
            ++count;
        }
    }}
    for (int j=0;j<4;j++)
        printf("Shutter %u probes %d midpoints vs 128 RMS %.8g\n",count,samples[j],std::sqrt(square[j]/count));
    check(count==96*48 && square[0]>square[1] && square[1]>square[2] && square[2]>square[3],
          "Check temporal sampling of reflected direction");
}

static void compare(Device &dev,Pipeline analytic) {
    auto pipe=dev.pipeline(@"waveTriangles");
    auto g=lakeGrid();
    std::vector<float3> normals(g.vertices.size());
    std::vector<WaveResult> mesh(pixels);
    std::vector<double> builds,triangles,continuous;
    Score grid,surface,cpu;
    for (uint frame=0;frame<96;frame++) { @autoreleasepool {
        Experiment e;
        auto field=lake(frame);
        e.add(field);
        for (uint j=0;j<height;j++) for (uint i=0;i<width;i++)
            e.rays.push_back(camera(400+i,252+j,0));
        for (size_t i=0;i<g.vertices.size();i++) {
            auto &p=g.vertices[i];
            double h=0,dx=0,dz=0;
            for (uint j=0;j<field.count;j++) {
                auto w=field.terms[j];
                double a=double(p.x)*w.x+double(p.z)*w.y+w.w;
                h+=w.z*std::sin(a);
                double c=w.z*std::cos(a);
                dx+=w.x*c;
                dz+=w.y*c;
            }
            p.y=float(h);
            normals[i]=normalize(vec(-dx,1,-dz));
        }
        Acceleration as(dev,g);
        builds.push_back(as.gpuMs);
        auto input=dev.upload(e.rays),values=dev.upload(normals),output=dev.allocate(pixels*sizeof(WaveResult));
        auto draw=[&] {
            auto cmd=[dev.queue commandBuffer];
            auto enc=[cmd computeCommandEncoder];
            [enc setAccelerationStructure:as.bottom[0] atBufferIndex:0];
            [enc setBuffer:input offset:0 atIndex:1];
            [enc setBuffer:as.indices offset:0 atIndex:2];
            [enc setBuffer:values offset:0 atIndex:3];
            [enc setBuffer:output offset:0 atIndex:4];
            dispatch(enc,pipe,pixels);
            return finish(cmd);
        };
        if (frame%2==0) e.run(dev,analytic);
        draw();
        std::memcpy(mesh.data(),output.contents,output.length);
        std::vector<double> timings;
        for (int i=0;i<9;i++) {
            timings.push_back(draw());
            check(!std::memcmp(mesh.data(),output.contents,output.length),"Unstable mesh");
        }
        std::sort(timings.begin(),timings.end());
        triangles.push_back(timings[4]);
        if (frame%2) e.run(dev,analytic);
        continuous.push_back(e.medianMs);
        grid.frame(e,mesh);
        surface.frame(e,e.gpu);
        cpu.frame(e,e.cpu);
    }}
    grid.report("Triangles");
    surface.report("Metal continuous");
    cpu.report("CPU continuous");
    auto median=[](std::vector<double> &times) {
        std::sort(times.begin(),times.end());
        return .5*(times[47]+times[48]);
    };
    printf("Metal median ms mesh build %.5f triangle probe %.5f continuous probe %.5f\n",
           median(builds),median(triangles),median(continuous));
    for (auto score:{&cpu,&surface})
        check(score->peak<.000025 && score->change<grid.change,"Check lake visibility and temporal error");
}
}
