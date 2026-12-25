"""Meridian, an original astronomical clock. Dimensions in decimetres."""
from math import cos, sin, pi, tau, exp, sqrt
from random import Random


def create(stage):
    add, material = stage.add, stage.material
    rng = Random(84319)
    material("Champagne",(.98,.61,.23),True,.23)
    material("Pale gold",(.98,.82,.52),True,.29)
    material("Bronze",(.63,.285,.084),True,.34)
    material("Patina",(.12,.18,.19),True,.39)
    material("Obsidian",(.019,.043,.063),True,.32)
    material("Lapis",(.012,.098,.185),True,.32)
    material("Teal",(.021,.28,.30),True,.25)
    material("Ruby",(.38,.028,.011),True,.23)
    material("Garnet",(.049,.0016,.005))
    material("Nocturne",(.004,.011,.022))
    material("Stone",(.024,.032,.047),True,.51)
    material("Porcelain",(.86,.72,.45))
    material("Aquamarine",(.02,.57,.52),absorption=(3.5,.31,.5))
    material("Amber",(.8,.28,.04),absorption=(.14,2.8,7))

    def lathe(name,profile,n=96,smooth=True,closed=False,gap=0):
        vertices,faces,rows = [],[],[]
        for r,z in profile:
            row = []
            for i in range(n if r else 1):
                row.append(len(vertices))
                t = gap+(tau-2*gap)*i/(n-1 if gap else n)
                vertices.append((r*cos(t),r*sin(t),z))
            rows.append(row if r else row*n)
        for a,b in zip(rows,rows[1:]+rows[:int(closed)]):
            for i in range(int(bool(gap)),n):
                face = tuple(dict.fromkeys([a[i-1],a[i],b[i],b[i-1]]))
                faces.append(face)
        if gap:
            faces.extend([tuple(row[0] for row in rows),tuple(row[-1] for row in reversed(rows))])
        stage.mesh(name,vertices,faces,smooth)

    def sphere(name,n,m,smooth):
        lathe(name,[(0,-1)]+[(sin(pi*j/m),-cos(pi*j/m)) for j in range(1,m)]+[(0,1)],n,smooth)

    def ring(name,r,width,depth,bevel=.003,n=144,gap=0):
        a,b,h = r-width/2,r+width/2,depth/2
        d = min(bevel,width*.35,depth*.35)
        lathe(name,[(a,-h+d),(a+d,-h),(b-d,-h),(b,-h+d),(b,h-d),(b-d,h),
                    (a+d,h),(a,h-d)],n,False,True,gap)

    sphere("Sphere",96,48,True)
    sphere("Crystal",48,24,False)
    sphere("Bead",12,8,True)
    sphere("Grain",6,4,False)
    lathe("Spindle",[(0,-1),(1,-1),(1,1),(0,1)],48,False)
    lathe("Ray",[(0,-1),(1,0),(0,1)],4,False)
    lathe("Wire",[(0,-1),(1,-1),(1,1),(0,1)],8,False)
    lathe("Setting",[(0,-1),(.94,-1),(1,-.7),(1,.7),(.94,1),(0,1)],96,False)
    stage.mesh("Panel",[(-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0)],[(0,1,2,3)])
    stage.mesh("Index",[(x,y,z) for z in (-1,1) for y in (-1,1) for x in (-1,1)],
               [(0,2,3,1),(4,5,7,6),(0,1,5,4),(1,3,7,5),(3,2,6,7),(2,0,4,6)])
    z = 1.9
    centre = (0,0,z)
    def axis(group,pos,rotation,turn=0,parent=None):
        obj = add(group,group,None,None,pos,rotation,parent=parent)
        if turn:
            # Animate a complete local Z revolution. Opposite quaternion signs
            # encode the same end rotation and avoid re-evaluating sin(2π).
            x,y,t = rotation
            assert x==y==0 and abs(turn)==1
            keys = []
            for i in range(96):
                a = t/2+turn*pi*i/96
                keys.append((i+1,(cos(a),0,0,sin(a))))
            keys.append((97,tuple(-v for v in keys[0][1])))
            stage.spin(obj,keys)
        return obj

    group = "01   •   Escapement"
    add(group,"Basalt","Panel","Stone",scale=20)
    profile = [(0,.005),(.97,.005),(1.02,.045),(1.02,.082),(.99,.107),(.90,.11),(.84,.19),
               (.84,.27),(.77,.305),(.59,.34),(.52,.37),(.44,.42),(.35,.49),(.31,.57),
               (.29,.62),(.24,.7),(.24,.82),(.18,.85),(.13,.92),(.12,1.24),(0,1.24)]
    lathe("Foot",profile,144,False)
    add(group,"Stepped plinth","Foot","Obsidian")
    for i,(radius,height,depth,mat) in enumerate([
        (1.026,.07,.023,"Champagne"),(.986,.11,.013,"Pale gold"),(.86,.172,.018,"Bronze"),
        (.853,.201,.02,"Champagne"),(.853,.27,.013,"Champagne"),(.774,.304,.016,"Pale gold"),
        (.505,.382,.021,"Bronze"),(.321,.563,.024,"Champagne"),(.25,.692,.075,"Bronze"),
        (.247,.815,.03,"Champagne"),(.134,.93,.15,"Champagne")]):
        name = f"Bezel {i:02}"
        ring(name,radius,.032,depth)
        add(group,name,name,mat,(0,0,height))
    for i in range(96):
        a = tau*i/96
        add(group,"Fluting","Wire","Pale gold",(.841*cos(a),.841*sin(a),.235),scale=(.011,.011,.031))

    group = "02   •   Celestial globe"
    tilt = axis(group,centre,(-.065,-.28,.028))
    globe = axis(group,(0,0,0),(0,0,0),1,tilt)
    r = .781
    add(group,"Night sky","Sphere","Lapis",scale=r,parent=globe)
    for i in range(-4,5):
        a = i*pi/12
        name = f"Parallel {i:+d}"
        ring(name,r*cos(a),.005,.016 if i==0 else .004,.0006,96)
        add(group,name,name,"Champagne" if not i else "Patina",(0,0,r*sin(a)),parent=globe)
    ring("Longitude",r,.008,.004,.0006,96)
    for i in range(8):
        add(group,"Longitude","Longitude","Patina",rot=(pi/2,0,i*pi/8),parent=globe)
    for i in range(198):
        a,b = tau*rng.random(),rng.uniform(-1,1)
        c = sqrt(1-b*b)
        p = ((r+.002)*c*cos(a),(r+.002)*c*sin(a),(r+.002)*b)
        add(group,"Star chart","Grain","Pale gold",p,scale=rng.uniform(.004,.013),parent=globe)
    for i in range(15):
        angle = tau*i/15
        for j in (0,1):
            add(group,"Wind rose","Ray","Champagne",(r*sin(angle),-r*cos(angle),.099*(-1)**i),
                (0,j*pi/2,angle),(.016,.012,.069 if not j else .041),globe)
    # A raised, eight-point wind rose on each side of the rotating chart.
    for side in (-1,1):
        chart = axis(group,(0,side*.78,.04),(-side*pi/2,0,0),parent=globe)
        for i in range(16):
            a = tau*i/16
            length = [.162,.056,.111,.056][i%4]
            add(group,"Compass needle","Ray","Champagne" if i%2==0 else "Pale gold",
                (length*cos(a),length*sin(a),-.009 if i%2==0 else .004),
                (0,pi/2+.18 if i%2==0 else pi/2+.1,a),
                (.023,.05 if i%2==0 else .018,length),chart)
        add(group,"Compass boss","Setting","Champagne",scale=(.087,.087,.018),parent=chart)
        add(group,"Turquoise","Bead","Teal",(0,0,.014),scale=(.06,.06,.031),parent=chart)
        if side<0:
            ring("Compass rim",.215,.009,.012,.001,64)
        add(group,"Compass rim","Compass rim","Pale gold",(0,0,-.026),parent=chart)
    for sign in (-1,1):
        add(group,"Pole","Setting","Champagne",(0,0,sign*.777),scale=(.142,.142,.024),parent=globe)
        add(group,"Finial","Bead","Pale gold",(0,0,sign*.837),scale=.057,parent=globe)

    group = "03   •   Meridian dial"
    dial = axis(group,centre,(pi*.5,0,-.16))
    for i,(radius,w,d,mat) in enumerate([(1.348,.093,.077,"Bronze"),(1.392,.018,.105,"Champagne"),
                                          (1.304,.019,.103,"Champagne"),(1.444,.011,.025,"Pale gold")]):
        name = f"Dial {i}"
        ring(name,radius,w,d)
        add(group,name,name,mat,parent=dial)
    # Guilloché studs and alternating lengths around the face of the dial.
    for i in range(72):
        a = tau*i/72
        add(group,"Engraving","Bead","Champagne",(1.421*cos(a),1.421*sin(a),.009),
            scale=.014 if i%3 else .02,parent=dial)
    for i in range(180):
        a = i*tau/180
        s = .036 if i%5==0 else .017
        add(group,"Minute","Index","Pale gold",(1.35*cos(a),1.35*sin(a),.04),(0,0,a),(s,.004,.003),dial)
    for i in range(12):
        a = tau*i/12
        add(group,"Hour","Ray","Champagne",(1.443*cos(a),1.443*sin(a),0),(0,pi/2,a),(.042,.041,.098),dial)
        add(group,"Hour stud","Bead","Teal",(1.446*cos(a),1.446*sin(a),.032),scale=.025,parent=dial)
    for side in (-1,1):
        add(group,"Crown","Setting","Champagne",(0,0,z+side*1.458),scale=(.093,.093,.055))
        add(group,"Cabochon","Sphere","Ruby",(0,0,z+side*1.541),scale=.062)

    group = "04   •   Planetary gears"
    for i,(radius,angle,bank,heading,spin,mat) in enumerate([
            (1.01,1.19,-.68,.18,-1,"Pale gold"),(1.18,1.81,.87,-.24,1,"Champagne"),
            (1.88,.24,-.31,-.1,1,"Champagne"),(2.24,-.21,.32,.04,-1,"Bronze")]):
        # Local X rotation opens the orbit. Local Z rotates the aligned satellite.
        frame = axis(group,centre,(angle,bank,heading))
        wheel = axis(group,(0,0,0),(0,0,[2.02,3.6,.27,3.19][i]),spin,frame)
        name = f"Orbit {i}"
        ring(name,radius,.026 if i<2 else .014,.046 if i<2 else .024,gap=.121 if i==2 else 0)
        add(group,name,name,mat,parent=wheel)
        if i<2:
            for j in range(72):
                a = tau*j/72
                add(group,"Pin","Bead","Pale gold",(radius*cos(a),radius*sin(a),.026),scale=.009,parent=wheel)
        for side in (-1,1):
            size = [.077,.11,.221,.176][i] if side==1 else [.048,.06,.092,.082][i]
            colour = ["Ruby","Teal","Aquamarine","Champagne"][i] if side==1 else "Pale gold"
            pos = (radius*side,0,0)
            add(group,"Satellite","Sphere",colour,pos,scale=size,parent=wheel)
            if i>1 and side>0:
                name = f"Satellite hoop {i}"
                ring(name,size*1.23,.012,.027)
                add(group,"Planet ring",name,"Champagne",pos,(1.24,.3,-.22),parent=wheel)
        for j in range(16):
            a = tau*(j+.5)/16
            add(group,"Epicycle","Grain","Champagne",(radius*cos(a),radius*sin(a),0),
                scale=.023 if j%2 else .013,parent=wheel)

    group = "05   •   Drapery"
    # Soft folds rise at the edges of the composition. One continuous cut of cloth.
    def fold(u,v):
        x = 10*u-5
        y = 7*v-3.3
        edge = max(0,abs(x+.21*y)-1.01)
        phase = 5.6*x - 3.1*y + 1.56*sin(1.25*y+.62*x)+.23*sin(2*y+x)
        waves = .44+.298*cos(phase)+.074*cos(2*phase-.76)+.024*sin(2.9*phase+y)
        return (x,y,.008+edge*(.048+.12*waves)+.29*waves*min(1,edge)+
                (.024+.11*waves)*max(0,-y-1.05)+1.01*exp(-((x+3.56)**2+(y-1)**2)*.92)+.53*exp(-((x-3.3)**2+(y-1.6)**2)*.85))
    nx,ny = 148,78
    cloth = [fold(i/nx,j/ny) for j in range(ny+1) for i in range(nx+1)]
    faces = []
    for j in range(ny):
        for i in range(nx):
            k = j*(nx+1)+i
            faces.append((k,k+1,k+nx+2,k+nx+1))
    stage.mesh("Silk",cloth,faces,True)
    add(group,"Gathered silk","Silk","Garnet")
    # Two rows of braided brass trim on the near fold.
    for i in range(165):
        u = .16+.68*i/164
        v = .273+.051*sin(7.98*u-.65)
        x,y,h = fold(u,v)
        add(group,"Passementerie","Bead","Champagne",(x,y,h+.022),scale=.023)
    for i in range(16):
        side = (-1)**i
        u,v = .5+side*rng.uniform(.13,.303),rng.uniform(.19,.53)
        x,y,h = fold(u,v)
        size = rng.uniform(.028,.092)
        add(group,"Loose pearl","Bead","Champagne" if i%4 else "Porcelain",
            (x,y,h+size*.86),scale=size)
    for i,(u,v,size) in enumerate([(.317,.398,.228),(.661,.363,.149),(.739,.446,.225)]):
        x,y,h = fold(u,v)
        add(group,"Cut gem","Crystal",["Aquamarine","Amber","Aquamarine"][i],
            (x,y,h+size*.93),(.12,.2,.65*i),size)

    group = "06   •   Observatory"
    add(group,"Sapphire velvet","Panel","Nocturne",(0,7,3),(pi/2,0,0),18)
    for i in range(3):
        name = f"Arch {i}"
        ring(name,4.3+i*.18,.09 if i==1 else .02,.09)
        add(group,name,name,"Bronze",(0,5,.34),(pi/2,0,0))
    for i in range(280):
        x,y,h = rng.uniform(-5,5),rng.uniform(1,6),rng.uniform(.16,5.1)
        size = .004+.026*rng.random()**4
        add(group,"Stardust","Grain","Pale gold" if i%3 else "Porcelain",(x,y,h),scale=size)

    stage.light("Key • alabaster",(-3.65,-3,5.84),centre,(3.8,1.7),(1,.78,.5),11)
    stage.light("Rim • arctic",(4.83,1.65,4.1),centre,(1.16,3.22),(.23,.64,1),19)
    stage.light("Strip • pearl",(3.92,-2,1.3),centre,(.44,2.66),(1,.67,.32),3.5)
    stage.light("Apex",(-.32,.27,5),centre,(2,.32),(1,.92,.76),5)
    stage.light("Backdrop",(0,4.3,1.29),None,.34,(.08,.68,1),14)
    stage.light("Sunset",(-2.28,1.5,4.85),centre,(1.01,.48),(1,.26,.045),5)
    stage.light("Bounce • silk",(-1.21,-5.82,4.65),centre,(2.41,.78),(.93,.72,.47),2.78)
    stage.camera((0,-10,3.58),(0,0,1.67),50,2.4,(0,-.62,z))


def dawn(snapshot):
    """An independent macro study in fog. Replace all solid glass before adding haze."""
    for material in snapshot["materials"]:
        if material["kind"]=="dielectric":
            absorption = material["absorption"]
            colour = [.97,.48,.07] if absorption[2]>absorption[0] else [.07,.58,.62]
            material.clear()
            material.update(kind="conductor",color=colour,alpha=.09)
    snapshot["medium"] = dict(extinction=.089,albedo=.69,g=.62)
    camera = snapshot["camera"]
    yaw = -.34
    for field in ("eye","forward","right","up"):
        x,y,z = camera[field]
        scale = .489 if field in ("right","up") else 1
        camera[field] = [(x*cos(yaw)+z*sin(yaw))*scale,y*scale,(z*cos(yaw)-x*sin(yaw))*scale]
    camera.update(shift=[.145,.21],focus=.949,radius=.016)
    for i,light in enumerate(snapshot["lights"]):
        if "intensity" in light:
            light["intensity"] = [1.63,.39,.086]
        else:
            multiplier = [.30,.63,.45,.39,1,1.9,.24][i]
            light["emission"] = [c*multiplier for c in light["emission"]]
