// Standalone byte-exact Q4_K/Q6_K layout transitions for the HRX row64 layouts.
// The CPU maps mirror ggml-hrx/runtime/host-memory.cpp at be335351.
#include <hip/hip_runtime.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <random>
#include <string>
#include <vector>

#define HIP(call) do { hipError_t e = (call); if (e != hipSuccess) { \
    fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, hipGetErrorString(e)); exit(1); } } while (0)

enum class Format { q4, q6 };
enum class Direction { forward, inverse };

template<Format F, int Blocks> struct Shape {
    static constexpr int block_bytes = F == Format::q4 ? 144 : 210;
    static constexpr int tile_bytes = 64 * block_bytes;
    static constexpr int group_bytes = Blocks * tile_bytes;
};

template<Format F, int Blocks>
__host__ __device__ inline size_t native_offset(size_t packed) {
    constexpr size_t tile = Shape<F, Blocks>::tile_bytes;
    const size_t group = packed / Shape<F, Blocks>::group_bytes;
    const size_t within_group = packed % Shape<F, Blocks>::group_bytes;
    const size_t block = within_group / tile;
    const size_t within_tile = within_group % tile;
    size_t lane, source_byte;
    if constexpr (F == Format::q4) {
        const size_t field = within_tile / (64 * 16);
        const size_t within_field = within_tile % (64 * 16);
        lane = within_field / 16;
        source_byte = field * 16 + within_field % 16;
    } else {
        if (within_tile < 128) {
            lane = within_tile / 2;
            source_byte = 208 + within_tile % 2;
        } else if (within_tile < 1152) {
            const size_t scale = within_tile - 128;
            lane = scale / 16;
            const size_t within_scale = scale % 16;
            source_byte = 192 + (within_scale % 8) * 2 + within_scale / 8;
        } else {
            const size_t raw = within_tile - 1152;
            const size_t plane = raw / (64 * 32);
            const size_t within_plane = raw % (64 * 32);
            lane = within_plane / 32;
            const size_t half = plane / 3;
            const size_t field = plane % 3;
            source_byte = field == 2 ? 128 + half * 32 + within_plane % 32
                                     : half * 64 + field * 32 + within_plane % 32;
        }
    }
    return (group * 64 + lane) * Blocks * Shape<F, Blocks>::block_bytes +
           block * Shape<F, Blocks>::block_bytes + source_byte;
}

template<Format F, int Blocks, Direction D, bool Lds>
__global__ void convert(uint8_t * data, uint8_t * workspace, size_t groups) {
    constexpr size_t group_bytes = Shape<F, Blocks>::group_bytes;
    if constexpr (Lds) {
        __shared__ uint8_t staging[group_bytes];
        const size_t group = blockIdx.x;
        for (size_t i = threadIdx.x; i < group_bytes; i += blockDim.x) {
            staging[i] = data[group * group_bytes + i];
        }
        __syncthreads();
        for (size_t i = threadIdx.x; i < group_bytes; i += blockDim.x) {
            const size_t packed = group * group_bytes + i;
            const size_t native = native_offset<F, Blocks>(packed);
            if constexpr (D == Direction::forward) {
                data[packed] = staging[native - group * group_bytes];
            } else {
                data[native] = staging[i];
            }
        }
    } else {
        const size_t index = (blockIdx.x * blockDim.x + threadIdx.x) * 16;
        const size_t bytes = groups * group_bytes;
        if (index >= bytes) return;
        if constexpr (F == Format::q4) {
            const size_t native = native_offset<F, Blocks>(index);
            if constexpr (D == Direction::forward) {
                *reinterpret_cast<uint4 *>(workspace + index) = *reinterpret_cast<const uint4 *>(data + native);
            } else {
                *reinterpret_cast<uint4 *>(workspace + native) = *reinterpret_cast<const uint4 *>(data + index);
            }
        } else {
            // Q6's two-byte d values and interleaved scales need gathers.
            #pragma unroll
            for (int byte = 0; byte < 16; ++byte) {
                const size_t native = native_offset<F, Blocks>(index + byte);
                if constexpr (D == Direction::forward) workspace[index + byte] = data[native];
                else workspace[native] = data[index + byte];
            }
        }
    }
}

__global__ void copy_back(uint8_t * dst, const uint8_t * src, size_t bytes) {
    const size_t i = (blockIdx.x * blockDim.x + threadIdx.x) * 16;
    if (i < bytes) *reinterpret_cast<uint4 *>(dst + i) = *reinterpret_cast<const uint4 *>(src + i);
}

__global__ void initialize_native(uint8_t * dst, size_t bytes, uint32_t seed) {
    const size_t i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < bytes) {
        uint32_t x = static_cast<uint32_t>(i) ^ seed;
        x ^= x >> 16;
        x *= 0x7feb352dU;
        x ^= x >> 15;
        dst[i] = static_cast<uint8_t>(x);
    }
}

template<Format F, int Blocks, Direction D>
void launch_shape(uint8_t * data, uint8_t * workspace, size_t rows, hipStream_t stream) {
    constexpr size_t group_bytes = Shape<F, Blocks>::group_bytes;
    const size_t groups = rows / 64;
    const size_t bytes = groups * group_bytes;
    if constexpr (group_bytes <= 65536) {
        hipLaunchKernelGGL((convert<F, Blocks, D, true>), dim3(groups), dim3(256),
                           0, stream, data, workspace, groups);
    } else {
        hipLaunchKernelGGL((convert<F, Blocks, D, false>), dim3((bytes + 4095) / 4096),
                           dim3(256), 0, stream, data, workspace, groups);
        hipLaunchKernelGGL(copy_back, dim3((bytes + 4095) / 4096), dim3(256),
                           0, stream, data, workspace, bytes);
    }
    HIP(hipGetLastError());
}

template<Format F, Direction D>
void launch_blocks(int blocks, uint8_t * data, uint8_t * workspace, size_t rows, hipStream_t stream) {
    switch (blocks) {
        case 1: launch_shape<F, 1, D>(data, workspace, rows, stream); return;
        case 2: launch_shape<F, 2, D>(data, workspace, rows, stream); return;
        case 4: launch_shape<F, 4, D>(data, workspace, rows, stream); return;
        case 8: launch_shape<F, 8, D>(data, workspace, rows, stream); return;
        case 16: launch_shape<F, 16, D>(data, workspace, rows, stream); return;
        case 32: launch_shape<F, 32, D>(data, workspace, rows, stream); return;
        case 56: launch_shape<F, 56, D>(data, workspace, rows, stream); return;
        default: fprintf(stderr, "unsupported K=%d\n", blocks * 256); exit(2);
    }
}

void launch_one(Format format, int blocks, Direction direction, uint8_t * data,
                uint8_t * workspace, size_t rows, hipStream_t stream) {
    if (format == Format::q4) {
        if (direction == Direction::forward) launch_blocks<Format::q4, Direction::forward>(blocks, data, workspace, rows, stream);
        else launch_blocks<Format::q4, Direction::inverse>(blocks, data, workspace, rows, stream);
    } else {
        if (direction == Direction::forward) launch_blocks<Format::q6, Direction::forward>(blocks, data, workspace, rows, stream);
        else launch_blocks<Format::q6, Direction::inverse>(blocks, data, workspace, rows, stream);
    }
}

size_t launch(Format format, int blocks, Direction direction, uint8_t * data,
              uint8_t * workspace, size_t rows, size_t workspace_bytes, hipStream_t stream) {
    const size_t group_bytes = 64 * blocks * (format == Format::q4 ? 144 : 210);
    const size_t group_count = rows / 64;
    if (group_bytes <= 65536) {
        launch_one(format, blocks, direction, data, workspace, rows, stream);
        return 1;
    }
    const size_t groups_per_batch = workspace_bytes / group_bytes;
    if (groups_per_batch == 0) { fprintf(stderr, "workspace too small for group %zu\n", group_bytes); exit(2); }
    size_t dispatches = 0;
    for (size_t group = 0; group < group_count; group += groups_per_batch) {
        const size_t count = std::min(groups_per_batch, group_count - group);
        launch_one(format, blocks, direction, data + group * group_bytes, workspace, count * 64, stream);
        dispatches += 2;
    }
    return dispatches;
}

struct Tensor {
    Format format;
    int blocks;
    size_t rows;
    size_t bytes;
    uint8_t * data;
    uint8_t * seed;
    std::vector<uint8_t> native;
    std::vector<uint8_t> packed;
};

Tensor make_tensor(Format format, int k, size_t rows, uint32_t seed, bool oracle,
                   FILE * model = nullptr, size_t model_offset = 0) {
    const int blocks = k / 256;
    const size_t bytes = rows * blocks * (format == Format::q4 ? 144 : 210);
    Tensor t{format, blocks, rows, bytes, nullptr, nullptr, {}, {}};
    if (oracle) {
        t.native.resize(bytes);
        t.packed.resize(bytes);
        if (model) {
            const bool seek_failed = fseeko(model, static_cast<off_t>(model_offset), SEEK_SET) != 0;
            const bool read_failed = !seek_failed && fread(t.native.data(), 1, bytes, model) != bytes;
            const bool input_failed = seek_failed || read_failed;
            if (input_failed) {
                fprintf(stderr, "failed reading GGUF offset %zu, bytes %zu\n", model_offset, bytes);
                exit(1);
            }
        } else {
            std::mt19937 rng(seed);
            for (auto & byte : t.native) byte = static_cast<uint8_t>(rng());
        }
        const size_t block_bytes = format == Format::q4 ? 144 : 210;
        for (size_t group = 0; group < rows / 64; ++group) {
            for (int block = 0; block < blocks; ++block) {
                const size_t tile_base = (group * blocks + block) * 64 * block_bytes;
                for (size_t lane = 0; lane < 64; ++lane) {
                    const size_t source = (group * 64 + lane) * blocks * block_bytes + block * block_bytes;
                    if (format == Format::q4) {
                        for (size_t field = 0; field < 9; ++field) {
                            const size_t destination = tile_base + (field * 64 + lane) * 16;
                            memcpy(t.packed.data() + destination, t.native.data() + source + field * 16, 16);
                        }
                    } else {
                        memcpy(t.packed.data() + tile_base + lane * 2, t.native.data() + source + 208, 2);
                        for (size_t q = 0; q < 8; ++q) {
                            for (size_t half = 0; half < 2; ++half) {
                                const size_t destination = tile_base + 128 + (lane * 2 + half) * 8 + q;
                                t.packed[destination] = t.native[source + 192 + q * 2 + half];
                            }
                        }
                        for (size_t half = 0; half < 2; ++half) {
                            for (size_t field = 0; field < 3; ++field) {
                                const size_t destination = tile_base + 1152 +
                                                           ((half * 3 + field) * 64 + lane) * 32;
                                const size_t offset = field == 2 ? 128 + half * 32 : half * 64 + field * 32;
                                memcpy(t.packed.data() + destination, t.native.data() + source + offset, 32);
                            }
                        }
                    }
                }
            }
        }
        HIP(hipMalloc(&t.data, bytes + 64));
        HIP(hipMemcpy(t.data, t.native.data(), bytes, hipMemcpyHostToDevice));
        HIP(hipMemset(t.data + bytes, 0xa5, 64));
    } else {
        HIP(hipMalloc(&t.data, bytes));
        HIP(hipMalloc(&t.seed, bytes));
        if (model) {
            std::vector<uint8_t> source(bytes);
            const bool seek_failed = fseeko(model, static_cast<off_t>(model_offset), SEEK_SET) != 0;
            const bool read_failed = !seek_failed && fread(source.data(), 1, bytes, model) != bytes;
            const bool input_failed = seek_failed || read_failed;
            if (input_failed) {
                fprintf(stderr, "failed reading GGUF offset %zu, bytes %zu\n", model_offset, bytes);
                exit(1);
            }
            HIP(hipMemcpy(t.seed, source.data(), bytes, hipMemcpyHostToDevice));
        } else {
            hipLaunchKernelGGL(initialize_native, dim3((bytes + 255) / 256), dim3(256),
                               0, nullptr, t.seed, bytes, seed);
        }
        HIP(hipMemcpy(t.data, t.seed, bytes, hipMemcpyDeviceToDevice));
    }
    return t;
}

void check(const char * label, const std::vector<uint8_t> & expected, uint8_t * data) {
    std::vector<uint8_t> actual(expected.size());
    HIP(hipMemcpy(actual.data(), data, actual.size(), hipMemcpyDeviceToHost));
    if (actual != expected) {
        for (size_t i = 0; i < actual.size(); ++i) {
            if (actual[i] != expected[i]) {
                fprintf(stderr, "%s mismatch at %zu: got %u expected %u\n", label, i, actual[i], expected[i]);
                exit(1);
            }
        }
    }
}

void check_guard(uint8_t * data, size_t bytes) {
    uint8_t guard[64];
    HIP(hipMemcpy(guard, data + bytes, sizeof(guard), hipMemcpyDeviceToHost));
    for (uint8_t byte : guard) {
        if (byte != 0xa5) { fprintf(stderr, "guard overwritten at %zu\n", bytes); exit(1); }
    }
}

void correctness() {
    for (Format format : {Format::q4, Format::q6}) {
        for (int k : {256, 512, 1024, 2048, 4096, 14336}) {
            for (size_t rows : {size_t(64), size_t(192)}) {
                Tensor t = make_tensor(format, k, rows, k + rows, true);
                const size_t group_bytes = 64 * (k / 256) * (format == Format::q4 ? 144 : 210);
                uint8_t * workspace = nullptr;
                const size_t workspace_bytes = std::min(t.bytes, 2 * group_bytes);
                if (group_bytes > 65536) {
                    HIP(hipMalloc(&workspace, workspace_bytes + 64));
                    HIP(hipMemset(workspace + workspace_bytes, 0xa5, 64));
                }
                launch(format, k / 256, Direction::forward, t.data, workspace, rows, workspace_bytes, nullptr);
                HIP(hipDeviceSynchronize());
                check("forward", t.packed, t.data);
                check_guard(t.data, t.bytes);
                if (workspace) check_guard(workspace, workspace_bytes);
                launch(format, k / 256, Direction::inverse, t.data, workspace, rows, workspace_bytes, nullptr);
                HIP(hipDeviceSynchronize());
                check("inverse", t.native, t.data);
                check_guard(t.data, t.bytes);
                if (workspace) check_guard(workspace, workspace_bytes);
                launch(format, k / 256, Direction::forward, t.data, workspace, rows, workspace_bytes, nullptr);
                launch(format, k / 256, Direction::inverse, t.data, workspace, rows, workspace_bytes, nullptr);
                HIP(hipDeviceSynchronize());
                check("repeated", t.native, t.data);
                check_guard(t.data, t.bytes);
                if (workspace) HIP(hipFree(workspace));
                HIP(hipFree(t.data));
                printf("correct,%s,%d,%zu,%zu\n", format == Format::q4 ? "q4" : "q6", k, rows, group_bytes);
            }
        }
    }
}

void correctness_real(const char * manifest_path, const char * model_path) {
    std::ifstream input(manifest_path);
    FILE * model = fopen(model_path, "rb");
    const bool manifest_open_failed = !input;
    const bool model_open_failed = !model;
    const bool input_open_failed = manifest_open_failed || model_open_failed;
    if (input_open_failed) { fprintf(stderr, "cannot open real-data inputs\n"); exit(2); }
    std::string format_name;
    int k;
    size_t rows, offset;
    while (input >> format_name >> k >> rows >> offset) {
        Format format = format_name == "q4" ? Format::q4 : Format::q6;
        Tensor t = make_tensor(format, k, rows, 0, true, model, offset);
        uint8_t * workspace = nullptr;
        HIP(hipMalloc(&workspace, t.bytes + 64));
        HIP(hipMemset(workspace + t.bytes, 0xa5, 64));
        launch(format, k / 256, Direction::forward, t.data, workspace, rows, t.bytes, nullptr);
        HIP(hipDeviceSynchronize());
        check("real forward", t.packed, t.data);
        check_guard(t.data, t.bytes);
        check_guard(workspace, t.bytes);
        launch(format, k / 256, Direction::inverse, t.data, workspace, rows, t.bytes, nullptr);
        HIP(hipDeviceSynchronize());
        check("real inverse", t.native, t.data);
        check_guard(t.data, t.bytes);
        check_guard(workspace, t.bytes);
        printf("correct-real,%s,%d,%zu,%zu,%zu\n", format_name.c_str(), k, rows, t.bytes, offset);
        HIP(hipFree(workspace)); HIP(hipFree(t.data));
    }
    fclose(model);
}

void benchmark(const char * manifest_path, int samples, int mode, int workspace_mib,
               const char * model_path, bool graph_mode) {
    std::ifstream input(manifest_path);
    if (!input) { fprintf(stderr, "cannot open %s\n", manifest_path); exit(2); }
    FILE * model = model_path ? fopen(model_path, "rb") : nullptr;
    const bool model_was_requested = model_path != nullptr;
    const bool model_open_failed = model == nullptr;
    const bool required_model_failed = model_was_requested && model_open_failed;
    if (required_model_failed) { fprintf(stderr, "cannot open %s\n", model_path); exit(2); }
    std::vector<Tensor> tensors;
    std::string format_name;
    int k;
    size_t rows;
    size_t offset;
    size_t total = 0;
    while (input >> format_name >> k >> rows >> offset) {
        Format format = format_name == "q4" ? Format::q4 : Format::q6;
        Tensor t = make_tensor(format, k, rows, static_cast<uint32_t>(tensors.size()), false, model, offset);
        total += t.bytes;
        tensors.push_back(std::move(t));
    }
    if (model) fclose(model);
    uint8_t * workspace = nullptr;
    const size_t workspace_bytes = static_cast<size_t>(workspace_mib) * 1024 * 1024;
    HIP(hipMalloc(&workspace, workspace_bytes));
    hipStream_t stream;
    HIP(hipStreamCreateWithFlags(&stream, hipStreamNonBlocking));
    if (mode == 3) {
        for (auto & t : tensors) launch(t.format, t.blocks, Direction::forward,
                                       t.seed, workspace, t.rows, workspace_bytes, stream);
        HIP(hipStreamSynchronize(stream));
    }
    hipDeviceProp_t props{};
    HIP(hipGetDeviceProperties(&props, 0));
    printf("gpu,%s,%s,bytes,%zu,tensors,%zu,workspace,%zu\n", props.name, props.gcnArchName, total, tensors.size(), workspace_bytes);
    hipEvent_t start, end;
    HIP(hipEventCreate(&start)); HIP(hipEventCreate(&end));
    auto enqueue = [&]() {
        size_t dispatches = 0;
        if (mode == 3) {
            for (auto & t : tensors) dispatches += launch(t.format, t.blocks, Direction::inverse, t.data, workspace, t.rows, workspace_bytes, stream);
        } else {
            for (auto & t : tensors) dispatches += launch(t.format, t.blocks, Direction::forward, t.data, workspace, t.rows, workspace_bytes, stream);
        }
        if (mode == 2) {
            for (auto & t : tensors) dispatches += launch(t.format, t.blocks, Direction::inverse, t.data, workspace, t.rows, workspace_bytes, stream);
        }
        return dispatches;
    };
    hipGraph_t graph = nullptr;
    hipGraphExec_t graph_exec = nullptr;
    size_t graph_dispatches = 0;
    if (graph_mode) {
        HIP(hipStreamBeginCapture(stream, hipStreamCaptureModeGlobal));
        graph_dispatches = enqueue();
        HIP(hipStreamEndCapture(stream, &graph));
        HIP(hipGraphInstantiate(&graph_exec, graph, nullptr, nullptr, 0));
    }
    for (int warmup = 0; warmup < 2; ++warmup) {
        for (auto & t : tensors) HIP(hipMemcpyAsync(t.data, t.seed, t.bytes, hipMemcpyDeviceToDevice, stream));
        HIP(hipStreamSynchronize(stream));
        if (graph_mode) HIP(hipGraphLaunch(graph_exec, stream));
        else enqueue();
        HIP(hipStreamSynchronize(stream));
    }
    for (int sample = 0; sample < samples; ++sample) {
        for (auto & t : tensors) HIP(hipMemcpyAsync(t.data, t.seed, t.bytes, hipMemcpyDeviceToDevice, stream));
        HIP(hipStreamSynchronize(stream));
        const auto wall_start = std::chrono::steady_clock::now();
        HIP(hipEventRecord(start, stream));
        size_t dispatches = graph_mode ? graph_dispatches : enqueue();
        if (graph_mode) HIP(hipGraphLaunch(graph_exec, stream));
        HIP(hipEventRecord(end, stream)); HIP(hipEventSynchronize(end));
        const auto wall_end = std::chrono::steady_clock::now();
        float ms = 0; HIP(hipEventElapsedTime(&ms, start, end));
        const double wall_ms = std::chrono::duration<double, std::milli>(wall_end - wall_start).count();
        printf("sample,%d,execution,%s,direction,%s,device_ms,%.6f,wall_ms,%.6f,dispatches,%zu,workspace_bytes,%zu\n",
               sample, graph_mode ? "graph" : "stream", mode == 2 ? "roundtrip" : mode == 3 ? "inverse" : "forward",
               ms, wall_ms, dispatches, workspace_bytes);
    }
    if (graph_exec) HIP(hipGraphExecDestroy(graph_exec));
    if (graph) HIP(hipGraphDestroy(graph));
    HIP(hipEventDestroy(start)); HIP(hipEventDestroy(end));
    HIP(hipStreamDestroy(stream));
    for (auto & t : tensors) { HIP(hipFree(t.data)); HIP(hipFree(t.seed)); }
    HIP(hipFree(workspace));
}

int main(int argc, char ** argv) {
    const bool no_arguments = argc == 1;
    const bool synthetic_requested = !no_arguments && strcmp(argv[1], "correct") == 0;
    const bool run_synthetic = no_arguments || synthetic_requested;
    if (run_synthetic) { correctness(); return 0; }
    const bool real_argument_count = argc == 4;
    const bool real_command = strcmp(argv[1], "correct-real") == 0;
    const bool run_real = real_argument_count && real_command;
    if (run_real) {
        correctness_real(argv[2], argv[3]); return 0;
    }
    const bool benchmark_argument_count = argc >= 3;
    const bool benchmark_command = strcmp(argv[1], "bench") == 0;
    const bool run_benchmark = benchmark_argument_count && benchmark_command;
    if (run_benchmark) {
        const bool execution_argument_present = argc > 7;
        const bool graph_requested = execution_argument_present && strcmp(argv[7], "graph") == 0;
        benchmark(argv[2], argc > 3 ? atoi(argv[3]) : 10, argc > 4 ? atoi(argv[4]) : 1,
                  argc > 5 ? atoi(argv[5]) : 16, argc > 6 ? argv[6] : nullptr,
                  graph_requested);
        return 0;
    }
    fprintf(stderr, "usage: %s correct | correct-real manifest gguf | bench manifest [samples] [mode: 1=forward,2=roundtrip,3=inverse] [workspace_mib] [gguf] [graph]\n", argv[0]);
    return 2;
}
