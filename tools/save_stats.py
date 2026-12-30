import gzip
import json
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("TRAFFICITY_SAVE")
if not path:
    raise SystemExit("用法: python tools/save_stats.py <存档.sav>（或先设置 TRAFFICITY_SAVE）")
data = gzip.decompress(open(path, "rb").read())
save = json.loads(data)

def count(obj):
    if isinstance(obj, dict):
        return len(obj), obj
    return 0, None

world = save.get("world", {})
print("=== top-level keys:", list(save.keys()))
print("world keys sample:", list(world.keys())[:40])

for key in ["buildings", "laneSections", "junctions", "intersections", "residents", "parkingSpaces", "parkingLots"]:
    if key in world:
        v = world[key]
        if isinstance(v, dict):
            print(f"{key}: {len(v)}")
        elif isinstance(v, list):
            print(f"{key}: {len(v)}")
        else:
            print(f"{key}: {type(v).__name__}")

# buildings breakdown
buildings = world.get("buildings")
if isinstance(buildings, dict):
    cats = {}
    for b in buildings.values():
        cat = b.get("buildingCategory") or b.get("category") or "?"
        cats[cat] = cats.get(cat, 0) + 1
    print("building categories:", cats)

# residents
residents = world.get("residents")
if isinstance(residents, dict):
    print("residents count:", len(residents))

# cars (top-level)
cars = save.get("cars")
if cars is not None:
    print("cars type:", type(cars).__name__, "len:", len(cars) if hasattr(cars, "__len__") else "?")
    if isinstance(cars, list) and cars:
        print("sample car keys:", list(cars[0].keys())[:20] if isinstance(cars[0], dict) else type(cars[0]).__name__)
    elif isinstance(cars, dict):
        k0 = next(iter(cars))
        print("sample car:", k0, type(cars[k0]).__name__)

carPaths = save.get("carPaths")
if carPaths is not None:
    print("carPaths type:", type(carPaths).__name__, "len:", len(carPaths) if hasattr(carPaths, "__len__") else "?")

# laneSections structure
ls = world.get("laneSections")
if ls is not None:
    print("laneSections type:", type(ls).__name__, "len:", len(ls) if hasattr(ls, "__len__") else "?")
    if isinstance(ls, dict):
        k0 = next(iter(ls))
        print("  sample key:", k0, "value type:", type(ls[k0]).__name__)

# look for parallel stores / cars
for key in world:
    if "parallel" in key.lower() or "car" in key.lower() or "resident" in key.lower():
        v = world[key]
        print(f"world['{key}']: {type(v).__name__}", len(v) if hasattr(v, "__len__") else "")
