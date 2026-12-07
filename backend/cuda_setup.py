"""Check out the pinned CUDA engine and compile the integration executable."""

import subprocess
from pathlib import Path

CUDA_REPOSITORY = "https://github.com/nmd-coder/pathfinding_gpu"
CUDA_REVISION = "e116115c9a898d1fa8718eebab91a85f354550d1"
CUDA_SOURCES = (
    "src/graph.cpp",
    "src/cpu_sssp.cpp",
    "src/verify.cpp",
    "src/term.cpp",
    "src/gpu_device.cu",
    "src/gpu_sssp.cu",
)


def clone_upstream(directory: Path) -> Path:
    directory = directory.resolve()
    if not (directory / ".git").exists():
        subprocess.run(
            ["git", "clone", "--no-checkout", CUDA_REPOSITORY, str(directory)],
            check=True,
        )

    subprocess.run(
        ["git", "checkout", "--detach", CUDA_REVISION],
        cwd=directory,
        check=True,
    )
    return directory


def compile_engine(upstream: Path, output: Path, architecture: str) -> Path:
    if not architecture.isdecimal():
        raise ValueError(f"Invalid CUDA architecture: {architecture}")

    output = output.resolve()
    candidate = output.with_suffix(".new")
    adapter = Path(__file__).with_name("engine.cpp").resolve()
    command = [
        "nvcc",
        "-std=c++17",
        "-O3",
        f"-arch=sm_{architecture}",
        "-lineinfo",
        "-Iinclude",
        "-Isrc",
        "-Xcompiler",
        "-O3,-fopenmp",
        str(adapter),
        *CUDA_SOURCES,
        "-o",
        str(candidate),
        "-lgomp",
    ]
    subprocess.run(command, cwd=upstream, check=True)
    candidate.replace(output)
    return output
