kernel void waveProbe(device const WaveRay *rays [[buffer(0)]],
                      constant WaveField *fields [[buffer(1)]],
                      device WaveResult *results [[buffer(2)]],
                      uint i [[thread_position_in_grid]]) {
    WaveRay ray=rays[i];
    WaveField field=fields[ray.field];
    results[i]=firstWave(ray,field);
}
