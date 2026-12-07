"""Build the shortest-distance car graph from an OpenStreetMap PBF."""

import hashlib
import json
import math
import shutil
import subprocess
import tempfile
from array import array
from pathlib import Path

import numpy as np
import osmium
import requests

from directions import ARC, index_roads, speed_kmh

PBF_URL = "https://download.geofabrik.de/asia/vietnam-latest.osm.pbf"
EARTH_RADIUS = 6_371_008.8
HIGHWAYS = {
    "motorway", "trunk", "primary", "secondary", "tertiary", "unclassified",
    "residential", "living_street", "service", "motorway_link", "trunk_link",
    "primary_link", "secondary_link", "tertiary_link",
}
BLOCKED_ACCESS = {"no", "private", "agricultural", "forestry", "customers", "delivery"}


def download_pbf(path):
    if path.is_file():
        return
    temporary = path.with_suffix(".part")
    with requests.get(PBF_URL, stream=True, timeout=(20, 120)) as response:
        response.raise_for_status()
        with temporary.open("wb") as file:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                file.write(chunk)
    temporary.replace(path)


def distance_m(lon_a, lat_a, lon_b, lat_b):
    phi_a, phi_b = math.radians(lat_a), math.radians(lat_b)
    dlon = math.radians(lon_b - lon_a)
    a = math.sin((phi_b - phi_a) / 2) ** 2 + math.cos(phi_a) * math.cos(phi_b) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS * math.asin(math.sqrt(min(1.0, a)))


class Roads(osmium.SimpleHandler):
    def __init__(self, arcs, road_records, bounds):
        super().__init__()
        self.arcs = arcs
        self.road_records = road_records
        self.bounds = bounds
        self.ids = {}
        self.coordinates = array("i")
        self.count = 0
        self.sample = None
        self.labels = {}

    def label(self, name, highway, roundabout, speed):
        key = (name, highway, roundabout, speed)
        if key not in self.labels:
            self.labels[key] = len(self.labels) + 1
        return self.labels[key]

    def vertex(self, ref, lon, lat):
        if ref not in self.ids:
            self.ids[ref] = len(self.coordinates) // 2
            self.coordinates.extend((round(lat * 1e7), round(lon * 1e7)))
        return self.ids[ref]

    def way(self, way):
        tags = way.tags
        highway = tags.get("highway")
        if highway not in HIGHWAYS or tags.get("area") == "yes":
            return
        access = tags.get("motorcar") or tags.get("motor_vehicle") or tags.get("vehicle") or tags.get("access")
        if access in BLOCKED_ACCESS:
            return
        direction = tags.get("oneway:motorcar") or tags.get("oneway:motor_vehicle") or tags.get("oneway")
        if direction in {"reversible", "alternating"}:
            return
        reverse = direction in {"-1", "reverse"}
        roundabout = tags.get("junction") in {"roundabout", "circular"}
        forward_only = direction in {"yes", "1", "true"} or (
            direction is None and (highway in {"motorway", "motorway_link"} or tags.get("junction") == "roundabout")
        )
        name = (tags.get("name:vi") or tags.get("name") or tags.get("ref") or "").strip()
        speed = tags.get("maxspeed:motorcar") or tags.get("maxspeed")
        forward = self.label(name, highway, roundabout, speed_kmh(tags.get("maxspeed:forward") or speed, highway))
        backward = self.label(name, highway, roundabout, speed_kmh(tags.get("maxspeed:backward") or speed, highway))
        previous = None
        for node in way.nodes:
            if not node.location.valid():
                previous = None
                continue
            lon, lat = node.lon, node.lat
            if self.bounds:
                south, west, north, east = self.bounds
                if not (south <= lat <= north and west <= lon <= east):
                    previous = None
                    continue
            if previous is not None and previous[0] != node.ref:
                ref, from_lon, from_lat = previous
                source = self.vertex(ref, from_lon, from_lat)
                target = self.vertex(node.ref, lon, lat)
                cost = max(1, math.ceil(distance_m(from_lon, from_lat, lon, lat)))
                if not reverse:
                    self.arc(source, target, cost, forward, from_lon != lon or from_lat != lat)
                if not forward_only:
                    self.arc(target, source, cost, backward, from_lon != lon or from_lat != lat)
            previous = (node.ref, lon, lat)

    def arc(self, source, target, cost, road, distinct_coordinates):
        self.arcs.write(f"{source} {target} {cost}\n")
        self.road_records.write(ARC.pack(source, target, road))
        self.count += 1
        if self.sample is None and distinct_coordinates:
            self.sample = [source, target]


def prepare(pbf, root, engine, bounds=None):
    with pbf.open("rb") as file:
        checksum = hashlib.file_digest(file, "sha256").hexdigest()
    profile = {"dataset": "OpenStreetMap Vietnam – Geofabrik", "pbf_sha256": checksum,
               "bounds": list(bounds) if bounds else None, "profile": "car-distance-v1", "unit": "m",
               "directions_schema": 1,
               "converter_sha256": hashlib.sha256(
                   Path(__file__).read_bytes() + Path(__file__).with_name("directions.py").read_bytes()
               ).hexdigest()}
    identity = hashlib.sha256(json.dumps(profile, sort_keys=True).encode()).hexdigest()
    output = root / f"osm-{identity}"
    manifest = output / "manifest.json"
    artifacts = ("road.csr", "coordinates.npy", "edge_roads.npy", "roads.json")
    if manifest.is_file() and all((output / name).is_file() for name in artifacts):
        return output, json.loads(manifest.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(dir=root) as work:
        work = Path(work)
        with (work / "arcs").open("w", encoding="ascii") as arcs, (work / "road_records").open("wb") as records:
            handler = Roads(arcs, records, bounds)
            handler.apply_file(str(pbf), locations=True, idx="sparse_mem_array")
        count, sample = handler.count, handler.sample
        if not count or sample is None:
            raise ValueError("No routable car graph in selected extract")
        coords = np.asarray(handler.coordinates, dtype="<i4").reshape(-1, 2)
        (work / "roads.json").write_text(json.dumps([
            {"name": name, "highway": highway, "roundabout": roundabout, "speed_kmh": speed}
            for name, highway, roundabout, speed in handler.labels
        ], ensure_ascii=False), encoding="utf-8")
        del handler
        with (work / "graph.txt").open("wb") as graph:
            graph.write(f"{len(coords)} {count}\n".encode("ascii"))
            # Planar coordinates for the existing scaled, admissible A* heuristic.
            for start in range(0, len(coords), 100_000):
                block = coords[start:start + 100_000]
                np.savetxt(graph, block[:, ::-1], fmt="%d")
            with (work / "arcs").open("rb") as arcs:
                shutil.copyfileobj(arcs, graph)
        subprocess.run([str(engine), "prepare", str(work / "graph.txt"), str(work / "road.csr")], check=True)
        print("Đang lập chỉ mục tên đường và vận tốc cho các cạnh…", flush=True)
        index_roads(work / "road.csr", work / "road_records", work / "edge_roads.npy")
        np.save(work / "coordinates.npy", coords, allow_pickle=False)
        profile.update(graph_sha256=identity, vertices=len(coords), edges=count, sample=sample)
        output.mkdir(exist_ok=True)
        for name in artifacts:
            (work / name).replace(output / name)
        (work / "manifest.json").write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
        (work / "manifest.json").replace(manifest)
    return output, profile
