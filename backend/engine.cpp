#include "cpu_sssp.h"
#include "gpu_sssp.h"
#include "verify.h"

#include <array>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>

namespace {
const std::array<std::pair<const char*, GpuAlgo>, 3> algorithms{{
    {"naive", GpuAlgo::NaiveRelax}, {"frontier", GpuAlgo::Frontier}, {"delta", GpuAlgo::DeltaStep}
}};

void require(bool condition, const std::string& message) {
    if (!condition) throw std::runtime_error(message);
}

void prepare(const char* input, const char* output) {
    std::ifstream file(input);
    EdgeList edges;
    edges.name = "OpenStreetMap Vietnam";
    u32 count = 0;
    require(bool(file >> edges.n >> count) && edges.n > 0 && count > 0, "Invalid graph header");
    edges.x.resize(edges.n);
    edges.y.resize(edges.n);
    edges.src.reserve(count);
    edges.dst.reserve(count);
    edges.w.reserve(count);
    for (u32 i = 0; i < edges.n; ++i)
        require(bool(file >> edges.x[i] >> edges.y[i]), "Invalid coordinates");
    for (u32 i = 0; i < count; ++i) {
        u32 from, to, weight;
        require(bool(file >> from >> to >> weight) && from < edges.n && to < edges.n && weight > 0,
                "Invalid edge");
        edges.src.push_back(from);
        edges.dst.push_back(to);
        edges.w.push_back(weight);
    }
    const auto graph = buildCSR(std::move(edges));
    require(saveBinary(graph, output), "Could not write CSR");
    std::cout << graph.n << " vertices, " << graph.m << " directed edges\n";
}

void query(const CSRGraph& graph, GpuSolver& gpu, u32 source, u32 target,
           const std::string& algorithm, bool astar) {
    GpuOptions options;
    bool found = false;
    for (const auto& [name, value] : algorithms) {
        if (algorithm == name) { options.algo = value; found = true; break; }
    }
    require(found && source < graph.n && target < graph.n, "Invalid route request");
    u32 cpuCost, gpuCost;
    double cpuMs;
    GpuRunResult result;
    if (astar) {
        const auto cpu = cpuAStar(graph, source, target);
        result = gpu.astar(source, target, options);
        cpuCost = cpu.dist;
        gpuCost = result.targetDist;
        cpuMs = cpu.ms;
    } else {
        const auto cpu = cpuDijkstra(graph, source);
        result = gpu.sssp(source, options);
        cpuCost = cpu.dist[target];
        gpuCost = result.dist[target];
        cpuMs = cpu.ms;
        if (gpuCost != INF_DIST) result.path = reconstructPath(result.parent, source, target);
    }
    const auto verified = verifyP2P(graph, source, target, cpuCost, gpuCost, result.path);
    require(verified.pass(), verified.firstError);
    std::cout << "{\"found\":" << (gpuCost == INF_DIST ? "false" : "true")
              << ",\"cost\":";
    if (gpuCost == INF_DIST) std::cout << "null";
    else std::cout << gpuCost;
    std::cout << ",\"cpu_ms\":" << cpuMs << ",\"gpu_ms\":" << result.ms
              << ",\"delta\":" << result.stats.delta
              << ",\"edges_scanned\":" << result.stats.edgesScanned << ",\"path\":[";
    for (size_t i = 0; i < result.path.size(); ++i) {
        if (i) std::cout << ',';
        std::cout << result.path[i];
    }
    std::cout << "]}\n" << std::flush;
}

void serve(const char* input) {
    CSRGraph graph;
    require(loadBinary(input, graph), "Could not load CSR");
    gpuWarmup();
    GpuSolver gpu(graph);
    std::cout << "{\"vertices\":" << graph.n << ",\"edges\":" << graph.m
              << ",\"device_bytes\":" << gpu.deviceBytes() << ",\"upload_ms\":" << gpu.uploadMs()
              << "}\n" << std::flush;
    for (std::string line; std::getline(std::cin, line);) {
        u32 source, target;
        std::string algorithm, mode;
        std::istringstream command(line);
        require(bool(command >> source >> target >> algorithm >> mode)
                    && (mode == "astar" || mode == "sssp"), "Invalid engine protocol");
        query(graph, gpu, source, target, algorithm, mode == "astar");
    }
}

void benchmark(const std::string& family, u32 size, u64 seed, u32 repeats, u32 delta) {
    require(repeats >= 5, "Benchmark requires at least five repeats");
    EdgeList edges;
    if (family == "rmat" && size == 262144) edges = genRMAT(18, 16, 100, seed);
    else if (family == "grid" && size == 10000) edges = genGridRoad(100, 100, seed);
    else if (family == "grid" && size == 100000) edges = genGridRoad(250, 400, seed);
    else if (family == "grid" && size == 1000000) edges = genGridRoad(1000, 1000, seed);
    else throw std::runtime_error("Unsupported benchmark graph");
    const auto graph = buildCSR(std::move(edges));
    const auto sources = pickSources(graph, 1, seed);
    require(!sources.empty(), "No benchmark source");
    const auto source = sources.front();
    gpuWarmup();
    GpuSolver gpu(graph);
    GpuOptions options;
    options.delta = delta;
    for (const auto& [name, algorithm] : algorithms) {
        options.algo = algorithm;
        gpu.sssp(source, options, false);
        std::cerr << "Warm-up complete: " << name << '\n';
    }
    for (u32 repeat = 1; repeat <= repeats; ++repeat) {
        const auto cpu = cpuDijkstra(graph, source);
        for (const auto& [name, algorithm] : algorithms) {
            options.algo = algorithm;
            const auto result = gpu.sssp(source, options);
            const auto check = verifySSSP(graph, source, cpu.dist, result.dist, result.parent, 16, seed);
            std::cerr << family << ' ' << graph.n << " repeat " << repeat << ' ' << name
                      << " checks=" << check.totalChecks() << ' ' << (check.pass() ? "PASS" : "FAIL") << '\n';
            require(check.pass(), check.firstError);
            require(cpu.ms > 0 && result.ms > 0, "Invalid timing");
            std::cout << "{\"algorithm\":\"" << name << "\",\"repeat\":" << repeat
                      << ",\"n\":" << graph.n << ",\"m\":" << graph.m << ",\"source\":" << source
                      << ",\"cpu_ms\":" << cpu.ms << ",\"gpu_ms\":" << result.ms
                      << ",\"delta\":" << result.stats.delta << ",\"checks\":" << check.totalChecks()
                      << ",\"upload_ms\":" << gpu.uploadMs()
                      << ",\"device_bytes\":" << gpu.deviceBytes() << "}\n" << std::flush;
        }
    }
}
} // namespace

int main(int argc, char** argv) {
    try {
        std::cout << std::setprecision(12);
        const std::string mode = argc > 1 ? argv[1] : "";
        if (mode == "prepare" && argc == 4) prepare(argv[2], argv[3]);
        else if (mode == "serve" && argc == 3) serve(argv[2]);
        else if (mode == "bench" && argc == 7)
            benchmark(argv[2], std::stoul(argv[3]), std::stoull(argv[4]),
                      std::stoul(argv[5]), std::stoul(argv[6]));
        else throw std::runtime_error("Usage: prepare INPUT CSR | serve CSR | bench FAMILY N SEED REPEATS DELTA");
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
