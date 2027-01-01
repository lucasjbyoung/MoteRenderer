// Fixed chart and working-set bounds for the standalone Metal comparison.
enum : uint { Side=33, Pixels=Side*Side, Lanes=256, Photons=65536, Bins=32,
              Cells=Bins*Bins, Outside=Cells, Pilot=8, PowerScale=60000 };
enum : uint { CosinePath, Cone, Guided, Merge, Mirror, ConeNet, CellNet };
struct Trial {
    uint mode,seed,blocks,pass;
    float lightX,radius;
    uint batch;
};
struct Photon {
    float x,y;
    uint power,ticket;
};
