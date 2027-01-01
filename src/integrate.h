// Shared path loop. Recompile with MOTE_LAYERED for the optional scattering model.
#ifdef MOTE_LAYERED
float3 layeredPath(WORLD world,Tables data,LOCAL const Settings &s,uint pixelId,uint sampleId) {
    constexpr bool Mapped=true;
    Interior inside{};
#else
template<bool Mapped>
inline float3 path(WORLD world,Tables data,LOCAL const Settings &s,uint pixelId,uint sampleId) {
#ifdef MOTE_PBR
#ifdef __METAL_VERSION__
    return layeredPath(world,data,s,pixelId,sampleId);
#else
    if (data.program) return layeredPath(world,data,s,pixelId,sampleId);
#endif
#endif
#endif
    uint base=scramble(scramble(pixelId)^s.seed);
    uint key=base^scramble(sampleId+0x40000000u);
    uint blockKey=scramble(base+scramble(sampleId>>5));
    float jx=s.independent?dimension(key,0):stratified(blockKey,sampleId,0,key);
    float jy=s.independent?dimension(key,1):stratified(blockKey,sampleId,1,key);
    reconstruct(s.camera,jx,jy);
    float x=2*(float(pixelId%s.width)+jx)/s.width-1;
    float y=1-2*(float(pixelId/s.width)+jy)/s.height;
    // Lens dimensions are distinct from all 64 allowed bounce blocks.
    CameraRay ray0=primary(s.camera,x,y,dimension(key,386),dimension(key,387));
    float3 o=ray0.o,d=ray0.d,displacement=vec(0),absorption=vec(0);
    float3 result=vec(0),weight=vec(1);
    RaySpread spread{};
    float lastPdf=0,etaScale=1;
    bool straightShadow=false,inGlass=false;
    FibreOrigin source{};
    for (uint depth=0;depth<=s.depth;++depth) {
        float t;
        uint emitter;
        uint visibilityMask=depth?SecondaryRayMask:CameraRayMask;
        float nearT=depth?0x1p-126f:cameraMinimum(s.camera,d);
        float farT=depth?1.e20f:cameraMaximum(s.camera,d);
        Contact hit=closest(world,data,o,d,visibilityMask,nearT,farT,t,emitter,source);
#ifdef __METAL_VERSION__
        // A polished boundary can carry a narrow camera beam onto
        // another shared edge. Keep secondary visibility on every probe.
        if (!depth || (lastPdf==0 && data.distribution->layers.count))
            hit=beamCoverage(world,data,s.camera,s.width,s.height,CameraRay{o,d},nearT,t,hit,
                             emitter<data.distribution->count,false,visibilityMask);
#endif
#ifdef MOTE_LAYERED
        hit=covered(world,data,leaving(Query{o,d,nearT,t,visibilityMask,0},source),hit,s,depth,key,0,spread);
        OpenPBR_PreparedBsdf prepared;
        Interior materialVolume{};
        bool solid=false;
        float3 exterior=vec(0);
#endif
        float startT=!depth && s.camera.nearClip>0?nearT:0;
        if (!depth && data.distribution->layers.count)
            absorption=initialAbsorption(data,o+startT*d,inGlass);
        PhasePair phases={};
        Medium fog=s.medium;
#ifdef __METAL_VERSION__
        fog.bounded=boundedFog;
#endif
        // Track membership independently of colour. Even clear, index-matched
        // glass displaces the atmosphere. Reflection never changes sides.
        // Clipping a solid before its exit cannot reveal the sky through
        // an infinite atmosphere. Decide this before excluding local air.
        bool distantVisible=fog.bounded || !fog.extinction;
        if (inGlass) { fog.extinction=0; fog.bounded=0; }
        // Both strategies for an explicit light connection must see the
        // same blockers. Split the BSDF/phase-sampled endpoint from the
        // continuation only when the two instance masks disagree. Ideal
        // specular paths have no NEE competitor and use secondary visibility.
        bool separate=lastPdf>0 && data.distribution->splitVisibility;
        if (separate && (emitter<data.distribution->count ||
                         (((Mapped && data.distribution->skyWidth) || data.distribution->hasSun) && distantVisible))) {
            Query q=leaving(Query{o,d,0x1p-126f,t,ShadowRayMask,0},source);
            Contact blocker=traceScene(world,data,q);
#ifdef MOTE_LAYERED
            blocker=covered(world,data,q,blocker,s,depth,key,0,spread);
#endif
            if (blocker.t<0) {
                float3 sigma=absorption;
#ifdef MOTE_LAYERED
                sigma+=inside.sigma;
#endif
                if (emitter<data.distribution->count) {
                    AreaLight light=data.lights[emitter];
                    float3 delta=t*d+displacement;
                    float3 toLight=light.kind==PointEmitter?light.center-o+displacement:delta;
                    result+=weight*finiteEndpoint(light,toLight,data.distribution->probability[emitter],lastPdf)*shadowBeer(fog,s.second,data,sigma,o-displacement,normalize(delta),length(delta));
                } else {
                    if (Mapped && data.distribution->skyWidth) {
                        SkyCell sky=skyLookup(data,d);
                        result+=weight*sky.value*shadowBeer(fog,s.second,data,sigma,o-displacement,d,t)*powerWeight(lastPdf,sky.pdf);
                    }
                    if (data.distribution->hasSun) result+=weight*sunlight(data,d,lastPdf)*shadowBeer(fog,s.second,data,sigma,o-displacement,d,t);
                }
            }
        }
        float boundary=hit.t<0?t:hit.t;
        // Restore displacement when measuring a glass segment, including
        // the final segment to an emitter at maximum depth.
        if (!depth && inGlass) {
            weight*=beer(absorption,boundary-startT);
        } else if (absorption.x>0 || absorption.y>0 || absorption.z>0) {
            float reach=length(boundary*d+displacement);
            // A surface-normal spawn offset shifts a grazing beam sideways.
            // Adding it back to the endpoint vector misses the extra travel
            // along the beam. For an ideal path, re-intersect the same finite
            // light from the physical vertex. Keep the traced segment when
            // only the displaced ray hits the light's edge.
            if (inGlass && lastPdf==0 && hit.t<0 && emitter<data.distribution->count) {
                float optical=emitterHit(data.lights[emitter],o-displacement,d);
                if (optical>0 && optical<farT) reach=optical;
            }
            weight*=beer(absorption,reach);
        }
        // Sample from the first visible point in air. Scattering flights
        // already include survival. An absorbing box can integrate it exactly.
        float flight=boundary,flightEnd=boundary;
        float3 flightOrigin=o;
        if (fog.bounded && hasPair(s.second)) {
            float base=pairAnchor(fog,s.second,o,d,boundary);
            if (base>0) {
                flightOrigin=rayResidual(o,base,d);
                flightEnd=boundary-base;
            }
            flight=pairFlight(fog,s.second,data,flightOrigin,d,startT-base,flightEnd,key,depth,weight,result,phases);
        } else if (fog.bounded && colouredFog(fog)) {
            FogSpan span=mediumSpan(fog,data,o,d,startT,boundary);
            if (span.length>0) {
                float lengthInFog;
                if (thermalFog(fog)) {
                    float3 glow=vec(0);
                    lengthInFog=traceDensity<true>(fog,data.density,span,-1,glow);
                    result+=weight*glow;
                } else lengthInFog=densityLength(fog,data.density,span);
                float step=fogFlight(fog,lengthInFog,key,depth,weight,result);
                if (step<lengthInFog)
                    flight=span.start+(griddedFog(fog)?walkDensity(fog,data.density,span,step):step);
                fog.albedo=1; // freeFlight already applied the RGB collision weight.
            }
        } else if (fog.extinction>0) {
            FogSpan span=fog.bounded?mediumSpan(fog,data,o,d,startT,boundary):FogSpan{startT,fmax(0.f,boundary-startT)};
            if (fog.bounded && fog.albedo==0)
                weight*=exp(-fog.extinction*densityLength(fog,data.density,span));
            else if (span.length>0) {
                float step=-log(1-dimension(key,388+depth))/fog.extinction;
                if (griddedFog(fog)) step=walkDensity(fog,data.density,span,step);
                if (step<span.length) flight=span.start+step;
            }
        }
#ifdef MOTE_LAYERED
        if (inside.sigma.x>0 || inside.sigma.y>0 || inside.sigma.z>0) {
            float reach=length(boundary*d+displacement);
            float t0=freeFlight(inside,reach,dimension(key,710+depth),dimension(key,388+depth),weight);
            if (t0<reach) {
                flight=fmax(0.f,t0-dot(displacement,d));
                flightOrigin=o;
                flightEnd=boundary;
            }
            fog.g=inside.g;
            fog.albedo=1;
            if (dot(weight,weight)==0) break;
        }
#endif
        bool volume=flight<flightEnd;
        if (!volume && hit.t<0) {
            if (separate || straightShadow) break;
            if (emitter<data.distribution->count) {
                AreaLight hitLight=data.lights[emitter];
                float3 toLight=(hitLight.kind==PointEmitter?hitLight.center-o:t*d)+displacement;
                result+=weight*finiteEndpoint(hitLight,toLight,data.distribution->probability[emitter],lastPdf);
            } else if (distantVisible) {
                if (Mapped && data.distribution->skyWidth) {
                    SkyCell sky=skyLookup(data,d);
                    result+=weight*sky.value*(lastPdf>0?powerWeight(lastPdf,sky.pdf):1.f);
                }
                if (data.distribution->hasSun) result+=weight*sunlight(data,d,lastPdf);
            }
            break;
        }
        // A mesh may itself emit at the last accepted endpoint. Never
        // advance to another scattering sample past the depth budget.
        if (depth==s.depth && volume) break;
        float3 p,n=vec(0),v=-d;
        float3 ns=vec(0);
        bool perturbed=false;
        float margin=0;
        float eta=1,contrast=0;
        float3 transmitted=vec(0);
        bool transmittedGlass=false;
        Material m={vec(0),0,1,Diffuse,0};
        if (volume) {
            if (fog.albedo==0) break;
            weight*=fog.albedo;
            p=flightOrigin+flight*d;
        } else {
            m=data.materials[data.objects[hit.object].material];
            if (depth==s.depth && m.kind!=OpenPBR &&
                (m.kind!=Diffuse || (m.emission.x==0 && m.emission.y==0 && m.emission.z==0))) break;
            SurfacePoint surface=surfacePoint(data,hit);
            p=surface.p; n=surface.n; margin=surface.margin;
            ns=n;
#ifdef MOTE_LAYERED
            if (m.kind==OpenPBR) {
                auto inputs=resolveSurface(data,m,hit,p,n,d,s,depth,spread);
                exterior=n;
                ns=fromBSDF(inputs.geometry_basis.n);
                perturbed=true;
                solid=!inputs.geometry_thin_walled;
                prepared=openpbr_prepare(inputs,toBSDF(weight),OpenPBR_BaseRgbWavelengths_nm,1.f,toBSDF(v));
                materialVolume=interiorOf(prepared);
                // Mesh emission has no competing explicit sampling technique.
                result+=weight*fromBSDF(prepared.emission);
                if (depth==s.depth) break;
            } else
#endif
            if (Mapped && data.slots[hit.object].flags) {
                SurfaceSlot slot=data.slots[hit.object];
                ns=mappedSurface(data,slot,hit,n,d,s,depth,m,spread);
                perturbed=bool(slot.flags&HasNormal) || slot.normalMap;
            }
            // Mesh emission is sampled by continuation rays only.
            if (m.kind==Diffuse) result+=weight*m.emission;
            if (depth==s.depth) break;
            bool entering=dot(n,v)>0;
            if (!entering) { n=-n; ns=-ns; }
            float outside=1;
            if (m.kind==Dielectric) {
                uint parent=enclosingMaterial(data,hit.object);
                transmittedGlass=entering || parent!=0;
                if (parent) outside=data.materials[parent-1].ior;
                transmitted=entering?m.absorption:(parent?data.materials[parent-1].absorption:vec(0));
            }
            eta=entering?m.ior/outside:outside/m.ior;
            if (nestedGlass(m)) {
                // Equal indices transmit straight but still exchange absorption.
                if (outside==m.ior) m.alpha=0;
                else contrast=entering?(m.ior-outside)/outside:(outside-m.ior)/m.ior;
            }
        }
        bool hair=hasFibre(m);
        FibreState fibre;
        source=FibreOrigin{};
        if (hair) {
            fibre=prepareFibre(data,m,hit,v,n);
            source=leavingFibre(data,hit);
        }
        uint dim=2+6*depth;
        bool multi=multipleGlass(m);
        uint selected=0;
        LightSample sample{};
        float pdf=0,distance=0;
        bool distant=false,discrete=false;
        float3 delta=vec(0),direction=vec(0);
        if (data.distribution->count) {
            float u=depth || s.independent?dimension(key,dim):stratified(blockKey,sampleId,2,key);
            float w=depth || s.independent?dimension(key,dim+1):stratified(blockKey,sampleId,3,key);
            // 388..452 are reserved for free flights, including the terminal event.
            if (data.distribution->count>1) {
                float pick=depth || s.independent?dimension(key,453+depth):stratified(blockKey,sampleId,453,key);
                selected=selectLight(data,pick);
            }
            AreaLight light=data.lights[selected];
            sample=sampleEmitter(light,p,u,w);
            delta=sample.delta;
            distant=light.kind==SunEmitter;
            discrete=light.kind!=RectangleEmitter && light.size==0;
            if (!distant || distantVisible) pdf=sample.pdf*data.distribution->probability[selected];
            if (pdf>0) {
                distance=distant?1.e20f:sqrt(dot(delta,delta));
                direction=distant?delta:delta/distance;
            }
        }
        bool illuminateSky=Mapped && data.distribution->sampleSky && distantVisible;
        SkyCell sky{};
        float3 skyDirection=vec(0);
        if (illuminateSky) {
            uint begin=517+3*depth;
            sky=skySample(data,dimension(key,begin),dimension(key,begin+1),dimension(key,begin+2),skyDirection);
        }
        FacetSample walk{};
        if (multi) {
            FacetLight finiteLight{direction,pdf,discrete},infiniteLight{skyDirection,sky.pdf,false};
            if (nestedGlass(m)) walk=facetWalk<true>(ns,v,m.alpha,eta,key,depth,finiteLight,infiniteLight,contrast);
            else walk=facetWalk(ns,v,m.alpha,eta,key,depth,finiteLight,infiniteLight);
            if (!walk.order) return vec(NAN);
        }
        if (pdf>0) {
            float3 l=direction;
            Evaluation e;
            if (volume) {
                e=phaseValue(phases,fog.g,dot(d,l));
            } else {
#ifdef MOTE_LAYERED
                if (m.kind==OpenPBR) e=pbrEvaluate(prepared,l);
                else
#endif
                e=multi?Evaluation{vec(walk.light),0}:hair?evaluateFibre(fibre,l):evaluate(m,ns,v,l,eta);
                if (perturbed) e.value*=shadingWeight(n,ns,v,l);
            }
            if (multi?e.value.x>0:e.pdf>0) {
                // Aim the displaced segment at the original sample. Keep BSDF,
                // solid angle and transmittance at the undisplaced surface.
                float3 start=hair?p:spawn(p,n,margin,l);
                float3 segment=distant?l:delta-(start-p);
                float reach=distant?distance:sqrt(dot(segment,segment));
                if (reach>0 && (volume || hair || dot(n,segment)*dot(n,l)>0)) {
                    Query shadow=leaving(Query{start,distant?l:segment/reach,0x1p-126f,reach*(1-0x1p-24f),ShadowRayMask,0},source);
                    if (!blockedByLight(data,selected,start,shadow.d,shadow.nearT,shadow.farT) &&
#ifdef MOTE_LAYERED
                        covered(world,data,shadow,traceScene(world,data,shadow),s,depth,key,1,RaySpread{}).t<0) {
#else
                        traceScene(world,data,shadow).t<0) {
#endif
                        float3 sigma=outgoingAbsorption(m,absorption,transmitted,n,l);
#ifdef MOTE_LAYERED
                        sigma+=solid?(dot(exterior,l)<0?materialVolume.sigma:vec(0)):inside.sigma;
#endif
                        float3 visibility=shadowBeer(fog,s.second,data,sigma,p,l,distance);
                        float mis=(multi || discrete)?1.f:powerWeight(pdf,e.pdf);
                        result+=weight*sample.radiance*e.value*(mis/pdf)*visibility;
                    }
                }
            }
        }
        // Infinite lights compete separately from finite emitters.
        if (illuminateSky) {
            float3 l=skyDirection;
            Evaluation e;
            if (volume) {
                e=phaseValue(phases,fog.g,dot(d,l));
            } else
#ifdef MOTE_LAYERED
            if (m.kind==OpenPBR) e=pbrEvaluate(prepared,l);
            else
#endif
            e=multi?Evaluation{vec(walk.sky),0}:hair?evaluateFibre(fibre,l):evaluate(m,ns,v,l,eta);
            if (perturbed) e.value*=shadingWeight(n,ns,v,l);
            if (multi?e.value.x>0:e.pdf>0) {
                float3 start=hair?p:spawn(p,n,margin,l);
                Query shadow=leaving(Query{start,l,0x1p-126f,1.e20f,ShadowRayMask,0},source);
                if (!blockedByLight(data,data.distribution->count,start,l,shadow.nearT,shadow.farT) &&
#ifdef MOTE_LAYERED
                    covered(world,data,shadow,traceScene(world,data,shadow),s,depth,key,2,RaySpread{}).t<0)
#else
                    traceScene(world,data,shadow).t<0)
#endif
                    result+=weight*sky.value*e.value*(powerWeight(sky.pdf,e.pdf)/sky.pdf)*
                            shadowBeer(fog,s.second,data,vec(0),p,l,1.e20f);
            }
        }
        float a=dimension(key,dim+2),b=dimension(key,dim+3);
        Scatter next;
#ifdef MOTE_LAYERED
        if (m.kind==OpenPBR) next=pbrScatter(prepared,a,b,dimension(key,dim+4));
        else
#endif
        if (multi) next=walk.next;
        else if (hair) next=sampleFibre(fibre,a,b,dimension(key,dim+4),dimension(key,775+depth));
        else next=volume?phaseSample(d,fog.g,a,b):scatter(m,ns,v,eta,a,b,dimension(key,dim+4));
        if (volume && phases.p>0) {
            auto mixture=phaseValue(phases,fog.g,dot(d,next.direction));
            next.weight=mixture.value/mixture.pdf;
            next.pdf=mixture.pdf; // The endpoint must compete with the same proposal.
        }
        if (perturbed) next.weight*=shadingWeight(n,ns,v,next.direction);
        weight*=next.weight;
        float peak=fmax(weight.x,fmax(weight.y,weight.z));
        if (peak<=0) break;
        etaScale*=next.etaScale;
        if (depth+1>=s.roulette) {
            float survival=fmin(.95f,fmax(.05f,peak*etaScale));
            if (dimension(key,dim+5)>=survival) break;
            weight/=survival;
        }
        if (Mapped && glassFootprints()) {
            NormalGradient gradient{};
            if (m.kind==Dielectric && m.alpha==0 &&
                glassGradient(data,data.slots[hit.object],hit,n,ns,gradient))
                throughGlass(spread,s,depth,hit.t,d,n,ns,next.direction,eta,gradient);
            else spread=RaySpread{};
        }
        // A shadow-transparent ideal pane replaces direct refraction by a
        // straight shadow connection. The previous non-delta vertex already
        // estimated analytic emitters and sky on that connection. Do not
        // add a second, refracted copy. Camera, reflection, unmarked glass,
        // mesh emission and subsequent scattering still use normal transport.
        straightShadow=(straightShadow || lastPdf>0) && m.kind==Dielectric && m.alpha==0 &&
                       dot(n,next.direction)<0 && (data.objects[hit.object].hidden&ShadowRayMask);
        lastPdf=next.pdf;
        d=next.direction; o=hair?p:spawn(p,n,margin,d);
        displacement=o-p;
#ifdef MOTE_LAYERED
        if (solid) inside=dot(exterior,d)<0?materialVolume:Interior{};
#endif
        if (m.kind==Dielectric && dot(n,d)<0) inGlass=transmittedGlass;
        absorption=outgoingAbsorption(m,absorption,transmitted,n,d);
    }
    return result;
}
