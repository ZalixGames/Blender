import bpy, json, math, os, random, time, urllib.parse, urllib.request

AREAS = {  # center (lat, lon)
    "peshawar_saddar": (34.0030, 71.5410),
    "islamabad_bluearea": (33.7120, 73.0600),
}
AREA = os.environ.get("AREA", "peshawar_saddar")
lat0, lon0 = AREAS[AREA]
HALF = 500  # meters: 1 km x 1 km
dlat = HALF / 111320
dlon = HALF / (111320 * math.cos(math.radians(lat0)))
bbox = f"{lat0-dlat},{lon0-dlon},{lat0+dlat},{lon0+dlon}"
query = (f'[out:json][timeout:90];(way["building"]({bbox});way["highway"]({bbox});'
         f'way["leisure"="park"]({bbox});way["landuse"="grass"]({bbox}););out geom;')

def download():
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                "https://overpass-api.de/api/interpreter",
                data=urllib.parse.urlencode({"data": query}).encode(),
                headers={"User-Agent": "city-game-builder/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)["elements"]
        except Exception as e:
            print("retry:", e)
            time.sleep(30)
    raise SystemExit("Map data download failed")

def xy(p):
    return ((p["lon"] - lon0) * 111320 * math.cos(math.radians(lat0)),
            (p["lat"] - lat0) * 111320)

def number(text):
    try:
        return float(str(text).split()[0])
    except (ValueError, IndexError):
        return None

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
random.seed(1)

def material(name, color):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = 0.85
    return m

walls = [material(f"wall{i}", c) for i, c in enumerate(
    [(0.55, 0.45, 0.33), (0.65, 0.62, 0.55), (0.4, 0.16, 0.1), (0.5, 0.5, 0.52)])]
road_mat = material("road", (0.03, 0.03, 0.035))
ground_mat = material("ground", (0.2, 0.17, 0.11))

batch = {}
WIDTH = {"motorway": 14, "trunk": 14, "primary": 12, "secondary": 10,
         "tertiary": 8, "residential": 6, "service": 4, "footway": 2, "path": 2}
count = {"buildings": 0, "roads": 0}

def add(mat, verts, faces):
    v, f = batch.setdefault(mat, ([], []))
    k = len(v)
    v.extend(verts)
    f.extend([tuple(i + k for i in face) for face in faces])

glass = material("glass", (0.03, 0.08, 0.14))
walk = material("sidewalk", (0.35, 0.33, 0.3))
white = material("paint", (0.8, 0.8, 0.75))
grass = material("grass", (0.04, 0.22, 0.02))
leaf = material("leaf", (0.02, 0.12, 0.015))
trunk = material("trunk", (0.1, 0.05, 0.02))
pole = material("pole", (0.06, 0.06, 0.07))

def box(mat, x, y, z0, z1, r):
    v = [(x + a*r, y + b*r, z) for z in (z0, z1) for a, b in ((-1,-1), (1,-1), (1,1), (-1,1))]
    add(mat, v, [(0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7), (4,5,6,7)])

def tree(x, y):
    box(trunk, x, y, 0, 2.2, 0.2)
    ring = [(x + 2*math.cos(i*math.pi/3), y + 2*math.sin(i*math.pi/3), 2) for i in range(6)]
    add(leaf, ring + [(x, y, 6)], [(i, (i+1) % 6, 6) for i in range(6)])

def strip(mat, a, b, w, z, shift=0):
    d = math.dist(a, b)
    nx, ny = -(b[1]-a[1]) / d, (b[0]-a[0]) / d
    v = [(p[0] + nx*(shift+s), p[1] + ny*(shift+s), z)
         for p, s in ((a, -w/2), (b, -w/2), (b, w/2), (a, w/2))]
    add(mat, v, [(0, 1, 2, 3)])

def along(a, b, t):
    return (a[0] + (b[0]-a[0])*t, a[1] + (b[1]-a[1])*t)

def inside(x, y, poly):
    hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y-y1) * (x2-x1) / (y2-y1):
            hit = not hit
    return hit

def building(pts, tags):
    area = sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
    if area < 0:
        pts.reverse()
    levels = number(tags.get("building:levels"))
    h = number(tags.get("height")) or (levels * 3.2 if levels else random.choice([3.5, 6.5, 9.5]))
    n = len(pts)
    wall = random.choice(walls)
    verts = [(x, y, 0) for x, y in pts] + [(x, y, h) for x, y in pts]
    faces = [(i, (i+1) % n, (i+1) % n + n, i + n) for i in range(n)]
    add(wall, verts, faces + [tuple(range(n, 2*n))])
    for a, b in zip(pts, pts[1:] + pts[:1]):
        d = math.dist(a, b)
        if d < 3:
            continue
        nx, ny = (b[1]-a[1]) / d * 0.06, -(b[0]-a[0]) / d * 0.06
        cols = int(d // 3)
        for floor in range(max(1, int(h // 3.2))):
            z = floor * 3.2 + 1
            for c in range(cols):
                p = along(a, b, (c + 0.25) / cols)
                q = along(a, b, (c + 0.75) / cols)
                add(glass, [(p[0]+nx, p[1]+ny, z), (q[0]+nx, q[1]+ny, z),
                            (q[0]+nx, q[1]+ny, z+1.5), (p[0]+nx, p[1]+ny, z+1.5)],
                    [(0, 1, 2, 3)])
        strip(walk, a, b, 0.5, h + 0.02)

def road(pts, kind):
    w = WIDTH.get(kind, 5)
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        if d == 0:
            continue
        if w >= 6:
            strip(walk, a, b, w + 4, 0.06)
        strip(road_mat, a, b, w, 0.1)
        if w >= 6:
            for i in range(int(d // 6)):
                strip(white, along(a, b, i*6/d), along(a, b, (i*6+3)/d), 0.2, 0.13)
        if w >= 8:
            nx, ny = -(b[1]-a[1]) / d, (b[0]-a[0]) / d
            for i in range(int(d // 30)):
                x, y = along(a, b, (i*30+15)/d)
                x, y = x + nx*(w/2+1), y + ny*(w/2+1)
                box(pole, x, y, 0, 6, 0.12)
                box(white, x, y, 6, 6.4, 0.3)

def park(pts):
    add(grass, [(x, y, 0.04) for x, y in pts], [tuple(range(len(pts)))])
    xs, ys = zip(*pts)
    want = min(150, int((max(xs)-min(xs)) * (max(ys)-min(ys)) / 150))
    for _ in range(want):
        x, y = random.uniform(min(xs), max(xs)), random.uniform(min(ys), max(ys))
        if inside(x, y, pts):
            tree(x, y)

for el in download():
    tags = el.get("tags", {})
    pts = [xy(p) for p in el.get("geometry", [])]
    if "highway" in tags and len(pts) >= 2:
        road(pts, tags["highway"])
        count["roads"] += 1
    elif len(pts) >= 4:
        pts = pts[:-1]
        if "building" in tags:
            building(pts, tags)
            count["buildings"] += 1
        else:
            park(pts)

print(count)
g = HALF + 50
add(ground_mat, [(-g, -g, 0), (g, -g, 0), (g, g, 0), (-g, g, 0)], [(0, 1, 2, 3)])

for mat, (verts, faces) in batch.items():
    mesh = bpy.data.meshes.new(mat.name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    scene.collection.objects.link(bpy.data.objects.new(mat.name, mesh))

os.makedirs("output", exist_ok=True)
bpy.ops.export_scene.gltf(filepath=f"output/{AREA}.glb", export_format="GLB")

cam_data = bpy.data.cameras.new("cam")
cam_data.clip_end = 5000
cam = bpy.data.objects.new("cam", cam_data)
cam.location = (0, -600, 320)
cam.rotation_euler = (math.radians(63), 0, 0)
scene.collection.objects.link(cam)
scene.camera = cam
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 4
sun.rotation_euler = (math.radians(45), 0, math.radians(35))
scene.collection.objects.link(sun)
scene.world = bpy.data.worlds.new("w")
scene.world.color = (0.35, 0.45, 0.6)

scene.render.engine = "CYCLES"
scene.cycles.samples = 24
scene.cycles.use_denoising = False
scene.render.resolution_x, scene.render.resolution_y = 1600, 1000
scene.render.filepath = os.path.abspath(f"output/{AREA}.png")
bpy.ops.render.render(write_still=True)
