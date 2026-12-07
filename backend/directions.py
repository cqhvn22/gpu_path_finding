"""Route metadata indexed by the CUDA graph's directed CSR edges."""

import json
import math
import re
import struct

import numpy as np

DEFAULT_SPEED = {
    "motorway": 90, "trunk": 70, "primary": 55, "secondary": 45, "tertiary": 40,
    "unclassified": 35, "residential": 30, "living_street": 20, "service": 20,
}
ARC = struct.Struct("<III")


def speed_kmh(value, highway):
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(km/h|kph|mph)?", value.strip(), re.IGNORECASE) if value else None
    if match:
        speed = float(match[1]) * (1.609344 if (match[2] or "").lower() == "mph" else 1)
        if 0 < speed <= 160:
            return speed
    return 35 if highway.endswith("_link") else DEFAULT_SPEED.get(highway, 30)


def csr_edges(path):
    with path.open("rb") as file:
        _, n, m, _, name_size = struct.unpack("<8sIIII", file.read(24))
    offset = 24 + name_size
    rows = np.memmap(path, mode="r", dtype="<u4", offset=offset, shape=(n + 1,))
    targets = np.memmap(path, mode="r", dtype="<u4", offset=offset + (n + 1) * 4, shape=(m,))
    return rows, targets


def index_roads(csr, records, output):
    rows, targets = csr_edges(csr)
    ids = np.lib.format.open_memmap(output, mode="w+", dtype="<u4", shape=targets.shape)
    with records.open("rb") as stream:
        while True:
            block = np.fromfile(stream, dtype="<u4", count=3 * 250_000).reshape(-1, 3)
            if not len(block):
                break
            source, target, road = block.T
            begin, end = rows[source], rows[source + 1]
            while len(begin):
                if np.any(begin >= end):
                    raise ValueError("Road metadata references an edge outside the CSR")
                matches = targets[begin] == target
                # Parallel edges share endpoint-derived distance. Use the highest
                # road record ID for a deterministic label on the first matching arc.
                np.maximum.at(ids, begin[matches], road[matches])
                pending = ~matches
                begin, end = begin[pending] + 1, end[pending]
                target, road = target[pending], road[pending]
    ids.flush()


def bearing(first, last):
    lat_a, lon_a = map(math.radians, first)
    lat_b, lon_b = map(math.radians, last)
    delta = lon_b - lon_a
    return math.degrees(math.atan2(math.sin(delta) * math.cos(lat_b),
        math.cos(lat_a) * math.sin(lat_b) - math.sin(lat_a) * math.cos(lat_b) * math.cos(delta)))


def maneuver(incoming, outgoing):
    angle = (outgoing - incoming + 180) % 360 - 180
    if abs(angle) >= 160:
        return "uturn"
    if abs(angle) < 30:
        return "continue"
    return "right" if angle > 0 else "left"


class RouteDirections:
    def __init__(self, directory):
        self.rows, self.targets = csr_edges(directory / "road.csr")
        self.ids = np.load(directory / "edge_roads.npy", mmap_mode="r", allow_pickle=False)
        self.roads = json.loads((directory / "roads.json").read_text(encoding="utf-8"))
        if self.ids.shape != self.targets.shape:
            raise ValueError("Road labels and CSR edges do not match")

    def edge_ids(self, path):
        roads = []
        for source, target in zip(path, path[1:]):
            start, end = self.rows[source], self.rows[source + 1]
            matches = np.flatnonzero(self.targets[start:end] == target)
            if not len(matches):
                raise ValueError("Returned route contains an edge outside the CSR")
            road = int(self.ids[start + matches[0]])
            if not road:
                raise ValueError("Returned route is missing road metadata")
            roads.append(road)
        return roads

    def describe(self, path, geometry):
        from osm_graph import distance_m

        if len(path) < 2:
            return {"duration_s": 0, "steps": []}
        road_ids = self.edge_ids(path)
        distances = [
            max(1, math.ceil(distance_m(a[1], a[0], b[1], b[0])))
            for a, b in zip(geometry, geometry[1:])
        ]
        steps = []
        elapsed = 0.0
        previous_road = None
        for i, road_id in enumerate(road_ids):
            road = self.roads[road_id - 1]
            distance = distances[i]
            elapsed += distance * 3.6 / road["speed_kmh"]
            if previous_road is not None and (road["roundabout"] and previous_road["roundabout"] or
                    (road["name"], road["highway"], road["roundabout"]) ==
                    (previous_road["name"], previous_road["highway"], previous_road["roundabout"])):
                steps[-1]["end_index"] = i + 1
                steps[-1]["distance_m"] += distance
            else:
                if road["roundabout"]:
                    action = "roundabout"
                elif previous_road is None:
                    action = "depart"
                elif previous_road["roundabout"]:
                    action = "exit_roundabout"
                else:
                    before, after = i - 1, i + 1
                    while before > steps[-1]["start_index"] and sum(distances[before:i]) < 12:
                        before -= 1
                    while after < len(road_ids) and road_ids[after] == road_id and sum(distances[i:after]) < 12:
                        after += 1
                    action = maneuver(bearing(geometry[before], geometry[i]), bearing(geometry[i], geometry[after]))
                steps.append({
                    "maneuver": action, "road": road["name"], "highway": road["highway"],
                    "distance_m": distance, "start_index": i, "end_index": i + 1,
                })
            previous_road = road
        return {"duration_s": round(elapsed), "steps": steps}
