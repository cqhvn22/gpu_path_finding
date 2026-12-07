"""Build the API adapter and CLI from the bundled CUDA sources."""

import subprocess
from pathlib import Path

CUDA_REVISION = "e116115c9a898d1fa8718eebab91a85f354550d1"
CUDA_SOURCES = (
    "src/graph.cpp",
    "src/cpu_sssp.cpp",
    "src/verify.cpp",
    "src/term.cpp",
    "src/gpu_device.cu",
    "src/gpu_sssp.cu",
)


def compile_engine(upstream: Path, output: Path, architecture: str) -> Path:
    adapter = Path(__file__).with_name("engine.cpp").resolve()
    return _compile_cuda(upstream, output, architecture, (str(adapter),))


def compile_cli(upstream: Path, output: Path, architecture: str) -> Path:
    return _compile_cuda(upstream, output, architecture, ("src/main.cpp", "src/report.cpp"))


def _compile_cuda(upstream: Path, output: Path, architecture: str, entry_sources: tuple[str, ...]) -> Path:
    if not architecture.isdecimal():
        raise ValueError(f"Invalid CUDA architecture: {architecture}")

    output = output.resolve()
    candidate = output.with_suffix(".new")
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
        *entry_sources,
        *CUDA_SOURCES,
        "-o",
        str(candidate),
        "-lgomp",
    ]
    subprocess.run(command, cwd=upstream, check=True)
    candidate.replace(output)
    return output
