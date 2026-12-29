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
query = f'[out:json][timeout:90];(way["building"]({bbox});way["highway"]({bbox}););out geom;'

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

def add(name, verts, faces, mat):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    scene.collection.objects.link(bpy.data.objects.new(name, mesh))

WIDTH = {"motorway": 14, "trunk": 14, "primary": 12, "secondary": 10,
         "tertiary": 8, "residential": 6, "service": 4, "footway": 2, "path": 2}
count = {"buildings": 0, "roads": 0}

for el in download():
    tags, geo = el.get("tags", {}), el.get("geometry", [])
    pts = [xy(p) for p in geo]
    if "building" in tags and len(pts) >= 4:
        pts = pts[:-1]
        area = sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
        if area < 0:
            pts.reverse()
        levels = number(tags.get("building:levels"))
        h = number(tags.get("height")) or (levels * 3.2 if levels else random.choice([3.5, 6.5, 9.5]))
        n = len(pts)
        verts = [(x, y, 0) for x, y in pts] + [(x, y, h) for x, y in pts]
        faces = [(i, (i+1) % n, (i+1) % n + n, i + n) for i in range(n)]
        faces.append(tuple(range(n, 2*n)))
        add(tags.get("name", "building"), verts, faces, random.choice(walls))
        count["buildings"] += 1
    elif "highway" in tags and len(pts) >= 2:
        w = WIDTH.get(tags["highway"], 5) / 2
        verts, faces = [], []
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            d = math.hypot(x2 - x1, y2 - y1)
            if d == 0:
                continue
            nx, ny = -(y2 - y1) / d * w, (x2 - x1) / d * w
            k = len(verts)
            verts += [(x1-nx, y1-ny, 0.1), (x2-nx, y2-ny, 0.1),
                      (x2+nx, y2+ny, 0.1), (x1+nx, y1+ny, 0.1)]
            faces.append((k, k+1, k+2, k+3))
        add(tags.get("name", "road"), verts, faces, road_mat)
        count["roads"] += 1

print(count)
g = HALF + 50
add("ground", [(-g, -g, 0), (g, -g, 0), (g, g, 0), (-g, g, 0)], [(0, 1, 2, 3)], ground_mat)

os.makedirs("output", exist_ok=True)
bpy.ops.export_scene.gltf(filepath=f"output/{AREA}.glb", export_format="GLB")

cam_data = bpy.data.cameras.new("cam")
cam_data.clip_end = 5000
cam = bpy.data.objects.new("cam", cam_data)
cam.location = (0, -1100, 850)
cam.rotation_euler = (math.radians(52), 0, 0)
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
