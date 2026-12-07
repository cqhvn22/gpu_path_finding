"""FastAPI wrapper for a single persistent CUDA engine on Linux."""

import hmac
import json
import logging
import os
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path
from queue import Empty, Queue
from threading import Lock, Thread
from typing import Annotated, Literal

import numpy as np
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from scipy.spatial import cKDTree

from directions import RouteDirections


class RoadIndex:
    def __init__(self, directory):
        self.metadata = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        self.coordinates = np.load(directory / "coordinates.npy", mmap_mode="r", allow_pickle=False)
        if self.coordinates.shape != (self.metadata["vertices"], 2):
            raise ValueError("OSM coordinate count differs from the manifest")
        xyz = np.empty((len(self.coordinates), 3), dtype=np.float64)
        for start in range(0, len(xyz), 100_000):
            stop = start + 100_000
            xyz[start:stop] = self.unit_vectors(self.coordinates[start:stop] / 1e7)
        self.tree = cKDTree(xyz)
        self.directions = RouteDirections(directory)

    @staticmethod
    def unit_vectors(points):
        lat, lon = np.radians(points).T
        return np.column_stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)))

    def snap(self, points):
        chord, ids = self.tree.query(self.unit_vectors(points))
        distance = 2 * 6_371_008.8 * np.arcsin(np.minimum(1.0, chord / 2))
        if np.any(distance > 2_000):
            raise HTTPException(422, "Có điểm cách mạng đường ô tô hơn 2 km. Hãy chọn gần đường hơn.")
        return ids.tolist(), distance.tolist()

    def geometry(self, ids):
        return (self.coordinates[ids] / 1e7).tolist()


class Engine:
    def __init__(self):
        self.process = subprocess.Popen(
            [os.environ["PF_ENGINE"], "serve", os.environ["PF_CSR"]],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
        )
        self.lock = Lock()
        self.responses = Queue()
        self.reader = Thread(target=self.read_output, daemon=True)
        self.reader.start()
        try:
            self.graph = self.receive(120)
        except BaseException:
            self.close()
            raise

    def read_output(self):
        try:
            for line in self.process.stdout:
                self.responses.put(line)
        finally:
            self.responses.put(None)

    def receive(self, timeout):
        try:
            line = self.responses.get(timeout=timeout)
        except Empty as error:
            raise TimeoutError("CUDA engine response timed out") from error
        if line is None:
            raise RuntimeError("CUDA engine exited; check server.log")
        return json.loads(line)

    def route(self, source, target, request):
        if not self.lock.acquire(blocking=False):
            raise HTTPException(503, "GPU đang xử lý truy vấn khác")
        try:
            if self.process.poll() is not None:
                raise RuntimeError("CUDA engine is unavailable")
            self.process.stdin.write(
                f"{source} {target} {request.algorithm} {request.mode}\n"
            )
            self.process.stdin.flush()
            return self.receive(90)
        except (OSError, ValueError, RuntimeError) as error:
            logging.getLogger("uvicorn.error").error("CUDA engine request failed: %s", error)
            self.close()
            raise HTTPException(503, "CUDA engine lỗi hoặc hết thời gian. Xem server.log.") from error
        finally:
            self.lock.release()

    def close(self):
        if self.process.poll() is None:
            if self.process.stdin and not self.process.stdin.closed:
                self.process.stdin.close()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        if self.process.stdout and not self.process.stdout.closed:
            self.reader.join(timeout=1)
            self.process.stdout.close()
        if self.process.stdin and not self.process.stdin.closed:
            self.process.stdin.close()


Latitude = Annotated[float, Field(strict=True, ge=-90, le=90)]
Longitude = Annotated[float, Field(strict=True, ge=-180, le=180)]


class RouteRequest(BaseModel):
    source: tuple[Latitude, Longitude]
    target: tuple[Latitude, Longitude]
    algorithm: Literal["naive", "frontier", "delta"] = "delta"
    mode: Literal["astar", "sssp"] = "astar"


@asynccontextmanager
async def lifespan(app):
    roads = RoadIndex(Path(os.environ["PF_ROADS"]))
    engine = Engine()
    try:
        if any(engine.graph[key] != roads.metadata[key] for key in ("vertices", "edges")):
            raise RuntimeError("CUDA CSR dimensions differ from the OSM manifest")
        app.state.roads = roads
        app.state.engine = engine
        try:
            yield
        finally:
            del app.state.roads
            del app.state.engine
    finally:
        engine.close()


TOKEN = os.environ["PF_TOKEN"]
app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("PF_ORIGINS", "http://localhost:8080,http://127.0.0.1:8080").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health")
def health():
    engine = app.state.engine
    if engine.process.poll() is not None:
        raise HTTPException(503, "CUDA engine is unavailable")
    return {
        "status": "ready", "backend": "cuda", **app.state.roads.metadata, **engine.graph,
    }


@app.post("/findpath")
def findpath(request: RouteRequest, authorization: Annotated[str | None, Header()] = None):
    if not authorization or not hmac.compare_digest(
        authorization.encode(), f"Bearer {TOKEN}".encode()
    ):
        raise HTTPException(401, "API token không hợp lệ")
    roads = app.state.roads
    ids, snap_distances = roads.snap([request.source, request.target])
    result = app.state.engine.route(*ids, request)
    geometry = roads.geometry(result["path"])
    directions = roads.directions.describe(result["path"], geometry) if result["found"] else {
        "duration_s": None, "steps": [],
    }
    return {
        **result, **request.model_dump(), "backend": "cuda", "verified": True,
        "graph_sha256": roads.metadata["graph_sha256"], "unit": "m",
        "snapped": roads.geometry(ids), "snap_m": snap_distances,
        "geometry": geometry, **directions,
        "speedup": result["cpu_ms"] / result["gpu_ms"] if result["gpu_ms"] > 0 else None,
    }
