#include "libretro.h"
#include "ps1_delta.h"

#include <GLES2/gl2.h>
#include <android/log.h>
#include <dirent.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <jni.h>
#include <sys/stat.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <mutex>
#include <string>
#include <vector>

#define LOG_TAG "DuskPS1Bridge"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define LOGW(...) __android_log_print(ANDROID_LOG_WARN, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

void init_dusk_vfs_interface(retro_vfs_interface* iface);

namespace {

constexpr size_t kAudioRingSamples = 65536; // stereo int16 samples (32768 frames)

struct CoreApi {
    void* handle = nullptr;
    retro_api_version_fn api_version = nullptr;
    retro_init_fn init = nullptr;
    retro_deinit_fn deinit = nullptr;
    retro_set_environment_fn set_environment = nullptr;
    retro_set_video_refresh_fn set_video_refresh = nullptr;
    retro_set_audio_sample_fn set_audio_sample = nullptr;
    retro_set_audio_sample_batch_fn set_audio_sample_batch = nullptr;
    retro_set_input_poll_fn set_input_poll = nullptr;
    retro_set_input_state_fn set_input_state = nullptr;
    retro_set_controller_port_device_fn set_controller_port_device = nullptr;
    retro_get_system_info_fn get_system_info = nullptr;
    retro_get_system_av_info_fn get_system_av_info = nullptr;
    retro_load_game_fn load_game = nullptr;
    retro_unload_game_fn unload_game = nullptr;
    retro_run_fn run = nullptr;
    retro_reset_fn reset = nullptr;
    retro_serialize_size_fn serialize_size = nullptr;
    retro_serialize_fn serialize = nullptr;
    retro_unserialize_fn unserialize = nullptr;
    retro_get_memory_data_fn get_memory_data = nullptr;
    retro_get_memory_size_fn get_memory_size = nullptr;
};

struct BridgeState {
    std::mutex core_mutex;
    std::mutex video_mutex;
    std::mutex audio_mutex;

    CoreApi api;
    bool core_initialized = false;
    bool game_loaded = false;

    std::string core_path;
    std::string system_dir;
    std::string save_dir;
    std::string last_error;

    unsigned pixel_format = RETRO_PIXEL_FORMAT_RGB565;
    double target_fps = 59.94;
    double sample_rate = 44100.0;
    float aspect_ratio = 4.0f / 3.0f;

    std::atomic<uint32_t> input_mask{0};

    // 双语虚拟光驱状态（zh=直读中文主盘，jp=通过 VFS v3 + DPD1 实时还原原版日文盘）
    std::mutex delta_mutex;
    std::atomic<bool> jp_mode_active{false};
    std::string language_mode = "zh";
    std::string virtual_bin_path;
    std::string delta_file_path;
    duskport::Ps1DeltaPatch delta_patch;

    // 视频帧缓冲（已归一化为 GL_RGB565 或 GL_RGBA8888）
    std::vector<uint8_t> video_buffer;
    unsigned frame_width = 0;
    unsigned frame_height = 0;
    unsigned frame_gl_format = GL_RGB;
    unsigned frame_gl_type = GL_UNSIGNED_SHORT_5_6_5;
    size_t frame_bytes_per_pixel = 2;
    bool frame_dirty = false;

    // 音频环形缓冲
    std::vector<int16_t> audio_ring = std::vector<int16_t>(kAudioRingSamples, 0);
    size_t audio_read_pos = 0;
    size_t audio_write_pos = 0;
    size_t audio_count = 0;

    // GLES 2.0 渲染状态
    GLuint program = 0;
    GLuint texture = 0;
    GLint attr_pos = -1;
    GLint attr_uv = -1;
    GLint uni_tex = -1;
    unsigned tex_width = 0;
    unsigned tex_height = 0;
    unsigned tex_gl_format = 0;
    unsigned tex_gl_type = 0;
    int view_width = 0;
    int view_height = 0;
};

BridgeState g_state;

void set_last_error(const std::string& msg) {
    g_state.last_error = msg;
    LOGE("%s", msg.c_str());
}

void core_log_printf(int level, const char* fmt, ...) {
    int prio = ANDROID_LOG_INFO;
    if (level == RETRO_LOG_DEBUG) {
        prio = ANDROID_LOG_DEBUG;
    } else if (level == RETRO_LOG_WARN) {
        prio = ANDROID_LOG_WARN;
    } else if (level == RETRO_LOG_ERROR) {
        prio = ANDROID_LOG_ERROR;
    }
    va_list args;
    va_start(args, fmt);
    __android_log_vprint(prio, "DuskPS1Core", fmt, args);
    va_end(args);
}

const char* lookup_core_variable(const char* key) {
    if (!key) return nullptr;
    if (std::strcmp(key, "pcsx_rearmed_bios") == 0) return "auto";
    if (std::strcmp(key, "pcsx_rearmed_region") == 0) return "auto";
    if (std::strcmp(key, "pcsx_rearmed_drc") == 0) return "enabled";
    if (std::strcmp(key, "pcsx_rearmed_pad1type") == 0) return "standard";
    if (std::strcmp(key, "pcsx_rearmed_pad2type") == 0) return "none";
    if (std::strcmp(key, "pcsx_rearmed_multitap") == 0) return "disabled";
    if (std::strcmp(key, "pcsx_rearmed_neon_enhancement_enable") == 0) return "disabled";
    if (std::strcmp(key, "pcsx_rearmed_neon_interlace_enable") == 0) return "disabled";
    if (std::strcmp(key, "pcsx_rearmed_spu_reverb") == 0) return "enabled";
    if (std::strcmp(key, "pcsx_rearmed_spu_interpolation") == 0) return "simple";
    if (std::strcmp(key, "pcsx_rearmed_show_bios_bootlogo") == 0) return "disabled";
    if (std::strcmp(key, "pcsx_rearmed_frameskip_type") == 0) return "disabled";
    if (std::strcmp(key, "pcsx_rearmed_dithering") == 0) return "enabled";
    if (std::strcmp(key, "pcsx_rearmed_cd_speed") == 0) return "1x";
    if (std::strcmp(key, "pcsx_rearmed_gpu_thread_rendering") == 0) return "sync";
    if (std::strcmp(key, "pcsx_rearmed_spu_thread") == 0) return "disabled";
    if (std::strcmp(key, "pcsx_rearmed_memcard1") == 0) return "libretro";
    if (std::strcmp(key, "pcsx_rearmed_memcard2") == 0) return "none";
    return nullptr;
}

bool environment_cb(unsigned cmd, void* data) {
    switch (cmd) {
        case RETRO_ENVIRONMENT_GET_CAN_DUPE:
            if (data) *static_cast<bool*>(data) = true;
            return true;

        case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
            if (data) *static_cast<const char**>(data) = g_state.system_dir.c_str();
            return true;

        case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
            if (data) *static_cast<const char**>(data) = g_state.save_dir.c_str();
            return true;

        case RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY:
            if (data) *static_cast<const char**>(data) = g_state.system_dir.c_str();
            return true;

        case RETRO_ENVIRONMENT_GET_LIBRETRO_PATH:
            if (data) *static_cast<const char**>(data) = g_state.core_path.c_str();
            return true;

        case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
            if (data) {
                static_cast<retro_log_callback*>(data)->log = core_log_printf;
                return true;
            }
            return false;

        case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: {
            if (!data) return false;
            unsigned fmt = *static_cast<unsigned*>(data);
            if (fmt == RETRO_PIXEL_FORMAT_RGB565 ||
                fmt == RETRO_PIXEL_FORMAT_XRGB8888 ||
                fmt == RETRO_PIXEL_FORMAT_0RGB1555) {
                g_state.pixel_format = fmt;
                LOGI("核心请求像素格式: %u", fmt);
                return true;
            }
            return false;
        }

        case RETRO_ENVIRONMENT_GET_VARIABLE: {
            if (!data) return false;
            auto* var = static_cast<retro_variable*>(data);
            var->value = lookup_core_variable(var->key);
            return var->value != nullptr;
        }

        case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
            if (data) *static_cast<bool*>(data) = false;
            return true;

        case RETRO_ENVIRONMENT_SET_GEOMETRY: {
            if (!data) return false;
            const auto* geom = static_cast<const retro_game_geometry*>(data);
            if (geom->aspect_ratio > 0.1f) {
                g_state.aspect_ratio = geom->aspect_ratio;
            } else if (geom->base_width > 0 && geom->base_height > 0) {
                g_state.aspect_ratio = static_cast<float>(geom->base_width) /
                                       static_cast<float>(geom->base_height);
            }
            return true;
        }

        case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO: {
            if (!data) return false;
            const auto* av = static_cast<const retro_system_av_info*>(data);
            if (av->timing.fps > 10.0 && av->timing.fps < 120.0) {
                g_state.target_fps = av->timing.fps;
            }
            if (av->timing.sample_rate > 8000.0 && av->timing.sample_rate < 192000.0) {
                g_state.sample_rate = av->timing.sample_rate;
            }
            if (av->geometry.aspect_ratio > 0.1f) {
                g_state.aspect_ratio = av->geometry.aspect_ratio;
            }
            return true;
        }

        case RETRO_ENVIRONMENT_GET_INPUT_DEVICE_CAPABILITIES:
            if (data) *static_cast<uint64_t*>(data) = (1ULL << RETRO_DEVICE_JOYPAD);
            return true;

        case RETRO_ENVIRONMENT_GET_OVERSCAN:
            if (data) *static_cast<bool*>(data) = false;
            return true;

        case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION:
            if (data) *static_cast<unsigned*>(data) = 0;
            return true;

        case RETRO_ENVIRONMENT_GET_DISK_CONTROL_INTERFACE_VERSION:
            if (data) *static_cast<unsigned*>(data) = 0;
            return true;

        case RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME:
        case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
        case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO:
        case RETRO_ENVIRONMENT_SET_VARIABLES:
        case RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL:
        case RETRO_ENVIRONMENT_SET_MESSAGE:
        case RETRO_ENVIRONMENT_SET_MEMORY_MAPS:
        case RETRO_ENVIRONMENT_SET_DISK_CONTROL_INTERFACE:
        case RETRO_ENVIRONMENT_SET_DISK_CONTROL_EXT_INTERFACE:
            return true;

        case RETRO_ENVIRONMENT_GET_LANGUAGE:
            if (data) *static_cast<unsigned*>(data) = 0;
            return true;

        case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE:
            if (data) *static_cast<int*>(data) = 3; // video | audio
            return true;

        case RETRO_ENVIRONMENT_GET_USERNAME:
            if (data) *static_cast<const char**>(data) = "DuskPort";
            return true;

        case RETRO_ENVIRONMENT_GET_VFS_INTERFACE: {
            if (!data) return false;
            auto* info = static_cast<retro_vfs_interface_info*>(data);
            if (info->required_interface_version > 3) {
                return false;
            }
            static retro_vfs_interface s_vfs_iface = {
                nullptr, nullptr, nullptr, nullptr, nullptr,
                nullptr, nullptr, nullptr, nullptr, nullptr,
                nullptr, nullptr, nullptr, nullptr, nullptr,
                nullptr, nullptr, nullptr, nullptr
            };
            ::init_dusk_vfs_interface(&s_vfs_iface);
            info->required_interface_version = 3;
            info->iface = &s_vfs_iface;
            return true;
        }

        default:
            return false;
    }
}

void push_audio_samples(const int16_t* data, size_t samples) {
    if (!data || samples == 0) return;
    std::lock_guard<std::mutex> lock(g_state.audio_mutex);
    for (size_t i = 0; i < samples; ++i) {
        if (g_state.audio_count == kAudioRingSamples) {
            // 丢弃最旧一帧立体声样本，避免积压延迟
            g_state.audio_read_pos = (g_state.audio_read_pos + 1) % kAudioRingSamples;
            g_state.audio_count--;
        }
        g_state.audio_ring[g_state.audio_write_pos] = data[i];
        g_state.audio_write_pos = (g_state.audio_write_pos + 1) % kAudioRingSamples;
        g_state.audio_count++;
    }
}

void audio_sample_cb(int16_t left, int16_t right) {
    int16_t pair[2] = {left, right};
    push_audio_samples(pair, 2);
}

size_t audio_sample_batch_cb(const int16_t* data, size_t frames) {
    if (!data || frames == 0) return 0;
    push_audio_samples(data, frames * 2);
    return frames;
}

void input_poll_cb() {
    // 输入位掩码通过 JNI 原子更新，无需轮询
}

int16_t input_state_cb(unsigned port, unsigned device, unsigned index, unsigned id) {
    if (port != 0 || device != RETRO_DEVICE_JOYPAD) {
        return 0;
    }
    uint32_t mask = g_state.input_mask.load(std::memory_order_acquire);
    if (id == RETRO_DEVICE_ID_JOYPAD_MASK) {
        return static_cast<int16_t>(mask & 0xFFFFu);
    }
    if (id < 16) {
        return ((mask >> id) & 1u) ? 1 : 0;
    }
    return 0;
}

void video_refresh_cb(const void* data, unsigned width, unsigned height, size_t pitch) {
    if (!data || width == 0 || height == 0) {
        return; // duped frame
    }
    std::lock_guard<std::mutex> lock(g_state.video_mutex);

    const unsigned fmt = g_state.pixel_format;
    if (fmt == RETRO_PIXEL_FORMAT_XRGB8888) {
        const size_t dst_bpp = 4;
        const size_t need = static_cast<size_t>(width) * height * dst_bpp;
        if (g_state.video_buffer.size() < need) {
            g_state.video_buffer.resize(need);
        }
        for (unsigned y = 0; y < height; ++y) {
            const auto* src_row = reinterpret_cast<const uint32_t*>(
                static_cast<const uint8_t*>(data) + y * pitch);
            uint8_t* dst_row = g_state.video_buffer.data() + static_cast<size_t>(y) * width * 4;
            for (unsigned x = 0; x < width; ++x) {
                uint32_t p = src_row[x];
                dst_row[x * 4 + 0] = static_cast<uint8_t>((p >> 16) & 0xFFu); // R
                dst_row[x * 4 + 1] = static_cast<uint8_t>((p >> 8) & 0xFFu);  // G
                dst_row[x * 4 + 2] = static_cast<uint8_t>(p & 0xFFu);         // B
                dst_row[x * 4 + 3] = 0xFFu;                                    // A
            }
        }
        g_state.frame_gl_format = GL_RGBA;
        g_state.frame_gl_type = GL_UNSIGNED_BYTE;
        g_state.frame_bytes_per_pixel = dst_bpp;
    } else if (fmt == RETRO_PIXEL_FORMAT_0RGB1555) {
        const size_t dst_bpp = 2;
        const size_t need = static_cast<size_t>(width) * height * dst_bpp;
        if (g_state.video_buffer.size() < need) {
            g_state.video_buffer.resize(need);
        }
        for (unsigned y = 0; y < height; ++y) {
            const auto* src_row = reinterpret_cast<const uint16_t*>(
                static_cast<const uint8_t*>(data) + y * pitch);
            auto* dst_row = reinterpret_cast<uint16_t*>(
                g_state.video_buffer.data() + static_cast<size_t>(y) * width * 2);
            for (unsigned x = 0; x < width; ++x) {
                uint16_t p = src_row[x];
                uint16_t r = (p >> 10) & 0x1Fu;
                uint16_t g = (p >> 5) & 0x1Fu;
                uint16_t b = p & 0x1Fu;
                dst_row[x] = static_cast<uint16_t>((r << 11) | (g << 6) | (g >> 4) | b);
            }
        }
        g_state.frame_gl_format = GL_RGB;
        g_state.frame_gl_type = GL_UNSIGNED_SHORT_5_6_5;
        g_state.frame_bytes_per_pixel = dst_bpp;
    } else {
        // RGB565 原样紧凑拷贝
        const size_t dst_bpp = 2;
        const size_t row_bytes = static_cast<size_t>(width) * dst_bpp;
        const size_t need = row_bytes * height;
        if (g_state.video_buffer.size() < need) {
            g_state.video_buffer.resize(need);
        }
        for (unsigned y = 0; y < height; ++y) {
            const uint8_t* src_row = static_cast<const uint8_t*>(data) + y * pitch;
            uint8_t* dst_row = g_state.video_buffer.data() + y * row_bytes;
            std::memcpy(dst_row, src_row, row_bytes);
        }
        g_state.frame_gl_format = GL_RGB;
        g_state.frame_gl_type = GL_UNSIGNED_SHORT_5_6_5;
        g_state.frame_bytes_per_pixel = dst_bpp;
    }

    g_state.frame_width = width;
    g_state.frame_height = height;
    g_state.frame_dirty = true;
}

template <typename T>
bool load_sym(void* handle, const char* name, T& out) {
    out = reinterpret_cast<T>(dlsym(handle, name));
    if (!out) {
        set_last_error(std::string("缺少 libretro 符号: ") + name);
        return false;
    }
    return true;
}

bool write_file_atomic(const std::string& path, const void* data, size_t size) {
    if (path.empty() || !data || size == 0) return false;
    std::string tmp = path + ".tmp";
    {
        std::ofstream ofs(tmp, std::ios::binary | std::ios::trunc);
        if (!ofs.is_open()) {
            LOGE("无法写入临时文件: %s", tmp.c_str());
            return false;
        }
        ofs.write(reinterpret_cast<const char*>(data), static_cast<std::streamsize>(size));
        ofs.flush();
        if (!ofs.good()) {
            LOGE("写入临时文件失败: %s", tmp.c_str());
            return false;
        }
    }
    if (std::rename(tmp.c_str(), path.c_str()) != 0) {
        LOGE("原子替换文件失败: %s -> %s (errno=%d)", tmp.c_str(), path.c_str(), errno);
        std::remove(tmp.c_str());
        return false;
    }
    return true;
}

bool flush_sram_locked(const std::string& srm_path) {
    if (!g_state.game_loaded || !g_state.api.get_memory_data || !g_state.api.get_memory_size) {
        return false;
    }
    if (srm_path.empty()) return false;
    size_t sz = g_state.api.get_memory_size(RETRO_MEMORY_SAVE_RAM);
    void* ptr = g_state.api.get_memory_data(RETRO_MEMORY_SAVE_RAM);
    if (!ptr || sz == 0) return false;
    return write_file_atomic(srm_path, ptr, sz);
}

void restore_sram_locked(const std::string& srm_path) {
    if (!g_state.game_loaded || !g_state.api.get_memory_data || !g_state.api.get_memory_size) {
        return;
    }
    if (srm_path.empty()) return;
    size_t sz = g_state.api.get_memory_size(RETRO_MEMORY_SAVE_RAM);
    void* ptr = g_state.api.get_memory_data(RETRO_MEMORY_SAVE_RAM);
    if (!ptr || sz == 0) return;

    std::ifstream ifs(srm_path, std::ios::binary | std::ios::ate);
    if (!ifs.is_open()) return;
    std::streamsize file_sz = ifs.tellg();
    if (file_sz <= 0) return;
    ifs.seekg(0, std::ios::beg);
    size_t copy_sz = std::min(sz, static_cast<size_t>(file_sz));
    ifs.read(reinterpret_cast<char*>(ptr), static_cast<std::streamsize>(copy_sz));
    LOGI("已恢复记忆卡存档: %s (%zu B)", srm_path.c_str(), copy_sz);
}

std::string jstring_to_utf8(JNIEnv* env, jstring str) {
    if (!str) return {};
    const char* chars = env->GetStringUTFChars(str, nullptr);
    if (!chars) return {};
    std::string out(chars);
    env->ReleaseStringUTFChars(str, chars);
    return out;
}

void unload_locked(const std::string& srm_path) {
    if (g_state.game_loaded) {
        flush_sram_locked(srm_path);
        if (g_state.api.unload_game) {
            g_state.api.unload_game();
        }
        g_state.game_loaded = false;
    }
    if (g_state.core_initialized && g_state.api.deinit) {
        g_state.api.deinit();
        g_state.core_initialized = false;
    }
    if (g_state.api.handle) {
        dlclose(g_state.api.handle);
        g_state.api = CoreApi{};
    }
    {
        std::lock_guard<std::mutex> lock(g_state.audio_mutex);
        g_state.audio_read_pos = 0;
        g_state.audio_write_pos = 0;
        g_state.audio_count = 0;
    }
    {
        std::lock_guard<std::mutex> lock(g_state.video_mutex);
        g_state.frame_width = 0;
        g_state.frame_height = 0;
        g_state.frame_dirty = false;
    }
}

GLuint compile_shader(GLenum type, const char* src) {
    GLuint s = glCreateShader(type);
    glShaderSource(s, 1, &src, nullptr);
    glCompileShader(s);
    GLint ok = 0;
    glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        char buf[512] = {};
        glGetShaderInfoLog(s, sizeof(buf), nullptr, buf);
        LOGE("Shader 编译失败: %s", buf);
        glDeleteShader(s);
        return 0;
    }
    return s;
}

constexpr const char* kVertSrc = R"(
attribute vec2 aPos;
attribute vec2 aUv;
varying vec2 vUv;
void main() {
    gl_Position = vec4(aPos, 0.0, 1.0);
    vUv = aUv;
}
)";

constexpr const char* kFragSrc = R"(
precision mediump float;
varying vec2 vUv;
uniform sampler2D uTex;
void main() {
    gl_FragColor = texture2D(uTex, vUv);
}
)";

} // namespace

// ---------------- libretro VFS v3 虚拟光驱实现 ----------------

struct retro_vfs_file_handle {
    FILE* fp = nullptr;
    std::string path;
    bool is_virtual_jp = false;
    int64_t virt_pos = 0;
    uint32_t cache_lba = 0xFFFFFFFFu;
    uint8_t cache_buf[duskport::kPs1SectorSize];
};

struct retro_vfs_dir_handle {
    DIR* dir = nullptr;
    struct dirent* cur = nullptr;
    std::string base_path;
};

static bool dusk_is_virtual_game_bin(const char* path) {
    if (!path || !g_state.jp_mode_active.load(std::memory_order_acquire)) {
        return false;
    }
    std::lock_guard<std::mutex> lock(g_state.delta_mutex);
    if (!g_state.delta_patch.is_loaded() || g_state.virtual_bin_path.empty()) {
        return false;
    }
    std::string req(path);
    if (req == g_state.virtual_bin_path) {
        return true;
    }
    // 兼容相对或规范化差异：末尾匹配 /game.bin
    const std::string suffix = "/game.bin";
    if (req.size() >= suffix.size() &&
        req.compare(req.size() - suffix.size(), suffix.size(), suffix) == 0) {
        return true;
    }
    return false;
}

static const char* dusk_vfs_get_path(retro_vfs_file_handle* stream) {
    return stream ? stream->path.c_str() : nullptr;
}

static retro_vfs_file_handle* dusk_vfs_open(const char* path, unsigned mode, unsigned /*hints*/) {
    if (!path) return nullptr;
    const bool read_only = (mode & RETRO_VFS_FILE_ACCESS_READ) && !(mode & RETRO_VFS_FILE_ACCESS_WRITE);
    if (read_only && dusk_is_virtual_game_bin(path)) {
        std::string base_bin;
        {
            std::lock_guard<std::mutex> lock(g_state.delta_mutex);
            base_bin = g_state.virtual_bin_path;
        }
        FILE* fp = std::fopen(base_bin.c_str(), "rb");
        if (!fp) {
            LOGE("VFS 虚拟日文盘无法打开基底镜像: %s", base_bin.c_str());
            return nullptr;
        }
        auto* h = new retro_vfs_file_handle();
        h->fp = fp;
        h->path = path;
        h->is_virtual_jp = true;
        h->virt_pos = 0;
        LOGI("VFS 虚拟光驱已映射为日文原盘: %s", path);
        return h;
    }

    const char* fmode = "rb";
    if ((mode & RETRO_VFS_FILE_ACCESS_READ_WRITE) == RETRO_VFS_FILE_ACCESS_READ_WRITE) {
        fmode = (mode & RETRO_VFS_FILE_ACCESS_UPDATE_EXISTING) ? "r+b" : "w+b";
    } else if (mode & RETRO_VFS_FILE_ACCESS_WRITE) {
        fmode = (mode & RETRO_VFS_FILE_ACCESS_UPDATE_EXISTING) ? "r+b" : "wb";
    }
    FILE* fp = std::fopen(path, fmode);
    if (!fp && (mode & RETRO_VFS_FILE_ACCESS_UPDATE_EXISTING) && (mode & RETRO_VFS_FILE_ACCESS_WRITE)) {
        fp = std::fopen(path, (mode & RETRO_VFS_FILE_ACCESS_READ) ? "w+b" : "wb");
    }
    if (!fp) return nullptr;
    auto* h = new retro_vfs_file_handle();
    h->fp = fp;
    h->path = path;
    h->is_virtual_jp = false;
    return h;
}

static int dusk_vfs_close(retro_vfs_file_handle* stream) {
    if (!stream) return -1;
    int rc = 0;
    if (stream->fp) {
        rc = std::fclose(stream->fp);
        stream->fp = nullptr;
    }
    delete stream;
    return rc == 0 ? 0 : -1;
}

static int64_t dusk_vfs_size(retro_vfs_file_handle* stream) {
    if (!stream || !stream->fp) return -1;
    if (stream->is_virtual_jp) {
        std::lock_guard<std::mutex> lock(g_state.delta_mutex);
        return g_state.delta_patch.virtual_size_bytes();
    }
    off_t cur = ftello(stream->fp);
    if (cur < 0) return -1;
    if (fseeko(stream->fp, 0, SEEK_END) != 0) return -1;
    off_t end = ftello(stream->fp);
    fseeko(stream->fp, cur, SEEK_SET);
    return static_cast<int64_t>(end);
}

static int64_t dusk_vfs_truncate(retro_vfs_file_handle* stream, int64_t length) {
    if (!stream || !stream->fp || stream->is_virtual_jp) return -1;
    return ftruncate(fileno(stream->fp), static_cast<off_t>(length)) == 0 ? 0 : -1;
}

static int64_t dusk_vfs_tell(retro_vfs_file_handle* stream) {
    if (!stream || !stream->fp) return -1;
    if (stream->is_virtual_jp) return stream->virt_pos;
    return static_cast<int64_t>(ftello(stream->fp));
}

static int64_t dusk_vfs_seek(retro_vfs_file_handle* stream, int64_t offset, int seek_position) {
    if (!stream || !stream->fp) return -1;
    if (stream->is_virtual_jp) {
        int64_t vlen = 0;
        {
            std::lock_guard<std::mutex> lock(g_state.delta_mutex);
            vlen = g_state.delta_patch.virtual_size_bytes();
        }
        int64_t next = stream->virt_pos;
        if (seek_position == RETRO_VFS_SEEK_POSITION_START) next = offset;
        else if (seek_position == RETRO_VFS_SEEK_POSITION_CURRENT) next += offset;
        else if (seek_position == RETRO_VFS_SEEK_POSITION_END) next = vlen + offset;
        else return -1;
        if (next < 0) return -1;
        stream->virt_pos = next;
        return next;
    }
    int whence = SEEK_SET;
    if (seek_position == RETRO_VFS_SEEK_POSITION_CURRENT) whence = SEEK_CUR;
    else if (seek_position == RETRO_VFS_SEEK_POSITION_END) whence = SEEK_END;
    if (fseeko(stream->fp, static_cast<off_t>(offset), whence) != 0) return -1;
    return static_cast<int64_t>(ftello(stream->fp));
}

static int64_t dusk_vfs_read(retro_vfs_file_handle* stream, void* s, uint64_t len) {
    if (!stream || !stream->fp || !s) return -1;
    if (stream->is_virtual_jp) {
        std::lock_guard<std::mutex> lock(g_state.delta_mutex);
        int64_t got = g_state.delta_patch.read_virtual(
            stream->fp, stream->virt_pos, static_cast<uint8_t*>(s),
            static_cast<size_t>(len), &stream->cache_lba, stream->cache_buf);
        if (got > 0) stream->virt_pos += got;
        return got;
    }
    size_t n = std::fread(s, 1, static_cast<size_t>(len), stream->fp);
    if (n == 0 && std::ferror(stream->fp)) return -1;
    return static_cast<int64_t>(n);
}

static int64_t dusk_vfs_write(retro_vfs_file_handle* stream, const void* s, uint64_t len) {
    if (!stream || !stream->fp || !s || stream->is_virtual_jp) return -1;
    size_t n = std::fwrite(s, 1, static_cast<size_t>(len), stream->fp);
    if (n == 0 && std::ferror(stream->fp)) return -1;
    return static_cast<int64_t>(n);
}

static int dusk_vfs_flush(retro_vfs_file_handle* stream) {
    if (!stream || !stream->fp) return -1;
    return std::fflush(stream->fp) == 0 ? 0 : -1;
}

static int dusk_vfs_remove(const char* path) {
    return path && std::remove(path) == 0 ? 0 : -1;
}

static int dusk_vfs_rename(const char* old_path, const char* new_path) {
    return (old_path && new_path && std::rename(old_path, new_path) == 0) ? 0 : -1;
}

static int dusk_vfs_stat(const char* path, int32_t* size) {
    if (!path) return 0;
    if (dusk_is_virtual_game_bin(path)) {
        if (size) {
            std::lock_guard<std::mutex> lock(g_state.delta_mutex);
            *size = static_cast<int32_t>(g_state.delta_patch.virtual_size_bytes());
        }
        return RETRO_VFS_STAT_IS_VALID;
    }
    struct stat st{};
    if (::stat(path, &st) != 0) return 0;
    int flags = RETRO_VFS_STAT_IS_VALID;
    if (S_ISDIR(st.st_mode)) flags |= RETRO_VFS_STAT_IS_DIRECTORY;
    else if (S_ISCHR(st.st_mode)) flags |= RETRO_VFS_STAT_IS_CHARACTER_SPECIAL;
    if (size) *size = static_cast<int32_t>(st.st_size);
    return flags;
}

static int dusk_vfs_mkdir(const char* dir) {
    if (!dir) return -1;
    if (::mkdir(dir, 0755) == 0) return 0;
    return errno == EEXIST ? -2 : -1;
}

static retro_vfs_dir_handle* dusk_vfs_opendir(const char* dir, bool /*include_hidden*/) {
    if (!dir) return nullptr;
    DIR* d = ::opendir(dir);
    if (!d) return nullptr;
    auto* h = new retro_vfs_dir_handle();
    h->dir = d;
    h->base_path = dir;
    return h;
}

static bool dusk_vfs_readdir(retro_vfs_dir_handle* dirstream) {
    if (!dirstream || !dirstream->dir) return false;
    dirstream->cur = ::readdir(dirstream->dir);
    return dirstream->cur != nullptr;
}

static const char* dusk_vfs_dirent_get_name(retro_vfs_dir_handle* dirstream) {
    return (dirstream && dirstream->cur) ? dirstream->cur->d_name : nullptr;
}

static bool dusk_vfs_dirent_is_dir(retro_vfs_dir_handle* dirstream) {
    if (!dirstream || !dirstream->cur) return false;
    if (dirstream->cur->d_type == DT_DIR) return true;
    std::string full = dirstream->base_path + "/" + dirstream->cur->d_name;
    struct stat st{};
    return ::stat(full.c_str(), &st) == 0 && S_ISDIR(st.st_mode);
}

static int dusk_vfs_closedir(retro_vfs_dir_handle* dirstream) {
    if (!dirstream) return -1;
    int rc = dirstream->dir ? ::closedir(dirstream->dir) : 0;
    delete dirstream;
    return rc == 0 ? 0 : -1;
}

void init_dusk_vfs_interface(retro_vfs_interface* iface) {
    iface->get_path = dusk_vfs_get_path;
    iface->open = dusk_vfs_open;
    iface->close = dusk_vfs_close;
    iface->size = dusk_vfs_size;
    iface->tell = dusk_vfs_tell;
    iface->seek = dusk_vfs_seek;
    iface->read = dusk_vfs_read;
    iface->write = dusk_vfs_write;
    iface->flush = dusk_vfs_flush;
    iface->remove = dusk_vfs_remove;
    iface->rename = dusk_vfs_rename;
    iface->truncate = dusk_vfs_truncate;
    iface->stat = dusk_vfs_stat;
    iface->mkdir = dusk_vfs_mkdir;
    iface->opendir = dusk_vfs_opendir;
    iface->readdir = dusk_vfs_readdir;
    iface->dirent_get_name = dusk_vfs_dirent_get_name;
    iface->dirent_is_dir = dusk_vfs_dirent_is_dir;
    iface->closedir = dusk_vfs_closedir;
}

extern "C" {

JNIEXPORT jboolean JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeLoadCore(
    JNIEnv* env, jobject /*thiz*/,
    jstring j_core_path, jstring j_system_dir, jstring j_save_dir) {
    std::lock_guard<std::mutex> lock(g_state.core_mutex);
    unload_locked({});

    g_state.core_path = jstring_to_utf8(env, j_core_path);
    g_state.system_dir = jstring_to_utf8(env, j_system_dir);
    g_state.save_dir = jstring_to_utf8(env, j_save_dir);
    g_state.last_error.clear();

    LOGI("加载 libretro 核心: %s", g_state.core_path.c_str());
    void* handle = dlopen(g_state.core_path.c_str(), RTLD_NOW | RTLD_LOCAL);
    if (!handle) {
        const char* err = dlerror();
        set_last_error(std::string("dlopen 失败: ") + (err ? err : "unknown"));
        return JNI_FALSE;
    }

    CoreApi api{};
    api.handle = handle;
    bool ok = true;
    ok &= load_sym(handle, "retro_api_version", api.api_version);
    ok &= load_sym(handle, "retro_init", api.init);
    ok &= load_sym(handle, "retro_deinit", api.deinit);
    ok &= load_sym(handle, "retro_set_environment", api.set_environment);
    ok &= load_sym(handle, "retro_set_video_refresh", api.set_video_refresh);
    ok &= load_sym(handle, "retro_set_audio_sample", api.set_audio_sample);
    ok &= load_sym(handle, "retro_set_audio_sample_batch", api.set_audio_sample_batch);
    ok &= load_sym(handle, "retro_set_input_poll", api.set_input_poll);
    ok &= load_sym(handle, "retro_set_input_state", api.set_input_state);
    ok &= load_sym(handle, "retro_set_controller_port_device", api.set_controller_port_device);
    ok &= load_sym(handle, "retro_get_system_info", api.get_system_info);
    ok &= load_sym(handle, "retro_get_system_av_info", api.get_system_av_info);
    ok &= load_sym(handle, "retro_load_game", api.load_game);
    ok &= load_sym(handle, "retro_unload_game", api.unload_game);
    ok &= load_sym(handle, "retro_run", api.run);
    ok &= load_sym(handle, "retro_reset", api.reset);
    ok &= load_sym(handle, "retro_serialize_size", api.serialize_size);
    ok &= load_sym(handle, "retro_serialize", api.serialize);
    ok &= load_sym(handle, "retro_unserialize", api.unserialize);
    ok &= load_sym(handle, "retro_get_memory_data", api.get_memory_data);
    ok &= load_sym(handle, "retro_get_memory_size", api.get_memory_size);

    if (!ok) {
        dlclose(handle);
        return JNI_FALSE;
    }

    if (api.api_version() != RETRO_API_VERSION) {
        set_last_error("libretro API 版本不匹配");
        dlclose(handle);
        return JNI_FALSE;
    }

    g_state.api = api;
    g_state.pixel_format = RETRO_PIXEL_FORMAT_RGB565;
    g_state.aspect_ratio = 4.0f / 3.0f;

    g_state.api.set_environment(environment_cb);
    g_state.api.set_video_refresh(video_refresh_cb);
    g_state.api.set_audio_sample(audio_sample_cb);
    g_state.api.set_audio_sample_batch(audio_sample_batch_cb);
    g_state.api.set_input_poll(input_poll_cb);
    g_state.api.set_input_state(input_state_cb);

    g_state.api.init();
    g_state.core_initialized = true;

    retro_system_info info{};
    g_state.api.get_system_info(&info);
    LOGI("核心就绪: %s %s (need_fullpath=%d)",
         info.library_name ? info.library_name : "unknown",
         info.library_version ? info.library_version : "",
         info.need_fullpath ? 1 : 0);
    return JNI_TRUE;
}

JNIEXPORT jboolean JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeLoadGame(
    JNIEnv* env, jobject /*thiz*/, jstring j_game_path, jstring j_srm_path) {
    std::lock_guard<std::mutex> lock(g_state.core_mutex);
    if (!g_state.core_initialized || !g_state.api.load_game) {
        set_last_error("核心尚未初始化");
        return JNI_FALSE;
    }

    if (g_state.game_loaded) {
        g_state.api.unload_game();
        g_state.game_loaded = false;
    }

    std::string game_path = jstring_to_utf8(env, j_game_path);
    std::string srm_path = jstring_to_utf8(env, j_srm_path);
    LOGI("加载 PS1 游戏镜像: %s", game_path.c_str());

    retro_game_info game{};
    game.path = game_path.c_str();
    game.data = nullptr;
    game.size = 0;
    game.meta = nullptr;

    if (!g_state.api.load_game(&game)) {
        set_last_error("retro_load_game 失败: " + game_path);
        return JNI_FALSE;
    }
    g_state.game_loaded = true;
    g_state.api.set_controller_port_device(0, RETRO_DEVICE_JOYPAD);

    retro_system_av_info av{};
    g_state.api.get_system_av_info(&av);
    if (av.timing.fps > 10.0 && av.timing.fps < 120.0) {
        g_state.target_fps = av.timing.fps;
    }
    if (av.timing.sample_rate > 8000.0 && av.timing.sample_rate < 192000.0) {
        g_state.sample_rate = av.timing.sample_rate;
    }
    if (av.geometry.aspect_ratio > 0.1f) {
        g_state.aspect_ratio = av.geometry.aspect_ratio;
    }
    LOGI("游戏已加载: %ux%u fps=%.2f sample_rate=%.0f aspect=%.3f",
         av.geometry.base_width, av.geometry.base_height,
         g_state.target_fps, g_state.sample_rate, g_state.aspect_ratio);

    restore_sram_locked(srm_path);
    return JNI_TRUE;
}

JNIEXPORT void JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeRunFrame(JNIEnv* /*env*/, jobject /*thiz*/) {
    std::lock_guard<std::mutex> lock(g_state.core_mutex);
    if (g_state.game_loaded && g_state.api.run) {
        g_state.api.run();
    }
}

JNIEXPORT void JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeReset(JNIEnv* /*env*/, jobject /*thiz*/) {
    std::lock_guard<std::mutex> lock(g_state.core_mutex);
    if (g_state.game_loaded && g_state.api.reset) {
        g_state.api.reset();
    }
}

JNIEXPORT void JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeUnload(
    JNIEnv* env, jobject /*thiz*/, jstring j_srm_path) {
    std::lock_guard<std::mutex> lock(g_state.core_mutex);
    unload_locked(jstring_to_utf8(env, j_srm_path));
}

JNIEXPORT jboolean JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeSetLanguageMode(
    JNIEnv* env, jobject /*thiz*/,
    jstring j_lang, jstring j_delta_path, jstring j_game_bin_path) {
    std::string lang = jstring_to_utf8(env, j_lang);
    std::string delta_path = jstring_to_utf8(env, j_delta_path);
    std::string bin_path = jstring_to_utf8(env, j_game_bin_path);

    std::lock_guard<std::mutex> lock(g_state.delta_mutex);
    g_state.virtual_bin_path = bin_path;
    if (lang == "jp") {
        if (delta_path.empty()) {
            g_state.jp_mode_active.store(false, std::memory_order_release);
            g_state.language_mode = "zh";
            return JNI_FALSE;
        }
        if (!g_state.delta_patch.is_loaded() || g_state.delta_file_path != delta_path) {
            std::string err;
            if (!g_state.delta_patch.load_from_file(delta_path, &err)) {
                LOGE("加载日文差分补丁失败: %s", err.c_str());
                g_state.jp_mode_active.store(false, std::memory_order_release);
                g_state.language_mode = "zh";
                return JNI_FALSE;
            }
            g_state.delta_file_path = delta_path;
            LOGI("已加载 DPD1 差分补丁: %s (target=%u sectors)",
                 delta_path.c_str(), g_state.delta_patch.target_sectors());
        }
        g_state.language_mode = "jp";
        g_state.jp_mode_active.store(true, std::memory_order_release);
        return JNI_TRUE;
    }

    g_state.language_mode = "zh";
    g_state.jp_mode_active.store(false, std::memory_order_release);
    return JNI_TRUE;
}

JNIEXPORT jboolean JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeIsJapaneseActive(
    JNIEnv* /*env*/, jobject /*thiz*/) {
    return g_state.jp_mode_active.load(std::memory_order_acquire) ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jboolean JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeReloadGame(
    JNIEnv* env, jobject /*thiz*/, jstring j_game_path, jstring j_srm_path) {
    std::lock_guard<std::mutex> lock(g_state.core_mutex);
    if (!g_state.core_initialized || !g_state.api.load_game) {
        set_last_error("核心尚未初始化");
        return JNI_FALSE;
    }
    std::string game_path = jstring_to_utf8(env, j_game_path);
    std::string srm_path = jstring_to_utf8(env, j_srm_path);

    if (g_state.game_loaded) {
        flush_sram_locked(srm_path);
        g_state.api.unload_game();
        g_state.game_loaded = false;
    }
    {
        std::lock_guard<std::mutex> alock(g_state.audio_mutex);
        g_state.audio_read_pos = 0;
        g_state.audio_write_pos = 0;
        g_state.audio_count = 0;
    }

    retro_game_info game{};
    game.path = game_path.c_str();
    if (!g_state.api.load_game(&game)) {
        set_last_error("切换语言重挂载失败: " + game_path);
        return JNI_FALSE;
    }
    g_state.game_loaded = true;
    g_state.api.set_controller_port_device(0, RETRO_DEVICE_JOYPAD);
    restore_sram_locked(srm_path);
    LOGI("已完成语言切换并重载游戏 (jp=%d)", g_state.jp_mode_active.load() ? 1 : 0);
    return JNI_TRUE;
}

JNIEXPORT void JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeSetInputMask(
    JNIEnv* /*env*/, jobject /*thiz*/, jint mask) {
    g_state.input_mask.store(static_cast<uint32_t>(mask), std::memory_order_release);
}

JNIEXPORT jint JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeDrainAudio(
    JNIEnv* env, jobject /*thiz*/, jshortArray out_arr, jint max_samples) {
    if (!out_arr || max_samples <= 0) return 0;
    std::lock_guard<std::mutex> lock(g_state.audio_mutex);
    size_t to_read = std::min(static_cast<size_t>(max_samples), g_state.audio_count);
    to_read &= ~static_cast<size_t>(1); // 保持 L/R 帧对齐
    if (to_read == 0) return 0;

    jshort* dst = env->GetShortArrayElements(out_arr, nullptr);
    if (!dst) return 0;

    for (size_t i = 0; i < to_read; ++i) {
        dst[i] = g_state.audio_ring[g_state.audio_read_pos];
        g_state.audio_read_pos = (g_state.audio_read_pos + 1) % kAudioRingSamples;
    }
    g_state.audio_count -= to_read;

    env->ReleaseShortArrayElements(out_arr, dst, 0);
    return static_cast<jint>(to_read);
}

JNIEXPORT jint JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeGetSampleRate(JNIEnv* /*env*/, jobject /*thiz*/) {
    return static_cast<jint>(std::llround(g_state.sample_rate));
}

JNIEXPORT jdouble JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeGetTargetFps(JNIEnv* /*env*/, jobject /*thiz*/) {
    return static_cast<jdouble>(g_state.target_fps);
}

JNIEXPORT jstring JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeGetLastError(JNIEnv* env, jobject /*thiz*/) {
    std::lock_guard<std::mutex> lock(g_state.core_mutex);
    return env->NewStringUTF(g_state.last_error.c_str());
}

JNIEXPORT jboolean JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeFlushSaveRam(
    JNIEnv* env, jobject /*thiz*/, jstring j_srm_path) {
    std::lock_guard<std::mutex> lock(g_state.core_mutex);
    return flush_sram_locked(jstring_to_utf8(env, j_srm_path)) ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jboolean JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeSaveState(
    JNIEnv* env, jobject /*thiz*/, jstring j_state_path) {
    std::lock_guard<std::mutex> lock(g_state.core_mutex);
    if (!g_state.game_loaded || !g_state.api.serialize_size || !g_state.api.serialize) {
        return JNI_FALSE;
    }
    size_t sz = g_state.api.serialize_size();
    if (sz == 0) return JNI_FALSE;
    std::vector<uint8_t> buf(sz);
    if (!g_state.api.serialize(buf.data(), sz)) {
        LOGE("retro_serialize 失败");
        return JNI_FALSE;
    }
    std::string path = jstring_to_utf8(env, j_state_path);
    return write_file_atomic(path, buf.data(), sz) ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jboolean JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeLoadState(
    JNIEnv* env, jobject /*thiz*/, jstring j_state_path) {
    std::lock_guard<std::mutex> lock(g_state.core_mutex);
    if (!g_state.game_loaded || !g_state.api.unserialize) {
        return JNI_FALSE;
    }
    std::string path = jstring_to_utf8(env, j_state_path);
    std::ifstream ifs(path, std::ios::binary | std::ios::ate);
    if (!ifs.is_open()) return JNI_FALSE;
    std::streamsize sz = ifs.tellg();
    if (sz <= 0) return JNI_FALSE;
    ifs.seekg(0, std::ios::beg);
    std::vector<uint8_t> buf(static_cast<size_t>(sz));
    if (!ifs.read(reinterpret_cast<char*>(buf.data()), sz)) return JNI_FALSE;
    return g_state.api.unserialize(buf.data(), buf.size()) ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT void JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeGlInit(JNIEnv* /*env*/, jobject /*thiz*/) {
    std::lock_guard<std::mutex> lock(g_state.video_mutex);
    if (g_state.program) {
        glDeleteProgram(g_state.program);
        g_state.program = 0;
    }
    if (g_state.texture) {
        glDeleteTextures(1, &g_state.texture);
        g_state.texture = 0;
    }

    GLuint vs = compile_shader(GL_VERTEX_SHADER, kVertSrc);
    GLuint fs = compile_shader(GL_FRAGMENT_SHADER, kFragSrc);
    if (!vs || !fs) {
        if (vs) glDeleteShader(vs);
        if (fs) glDeleteShader(fs);
        return;
    }
    GLuint prog = glCreateProgram();
    glAttachShader(prog, vs);
    glAttachShader(prog, fs);
    glLinkProgram(prog);
    glDeleteShader(vs);
    glDeleteShader(fs);

    GLint linked = 0;
    glGetProgramiv(prog, GL_LINK_STATUS, &linked);
    if (!linked) {
        char buf[512] = {};
        glGetProgramInfoLog(prog, sizeof(buf), nullptr, buf);
        LOGE("Program 链接失败: %s", buf);
        glDeleteProgram(prog);
        return;
    }

    g_state.program = prog;
    g_state.attr_pos = glGetAttribLocation(prog, "aPos");
    g_state.attr_uv = glGetAttribLocation(prog, "aUv");
    g_state.uni_tex = glGetUniformLocation(prog, "uTex");

    glGenTextures(1, &g_state.texture);
    glBindTexture(GL_TEXTURE_2D, g_state.texture);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    g_state.tex_width = 0;
    g_state.tex_height = 0;
    g_state.frame_dirty = (g_state.frame_width > 0 && g_state.frame_height > 0);
}

JNIEXPORT void JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeGlResize(
    JNIEnv* /*env*/, jobject /*thiz*/, jint width, jint height) {
    std::lock_guard<std::mutex> lock(g_state.video_mutex);
    g_state.view_width = width;
    g_state.view_height = height;
}

JNIEXPORT void JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeGlRender(JNIEnv* /*env*/, jobject /*thiz*/) {
    std::lock_guard<std::mutex> lock(g_state.video_mutex);
    glViewport(0, 0, g_state.view_width, g_state.view_height);
    glClearColor(0.0f, 0.0f, 0.0f, 1.0f);
    glClear(GL_COLOR_BUFFER_BIT);

    if (!g_state.program || !g_state.texture || g_state.frame_width == 0 || g_state.frame_height == 0) {
        return;
    }

    glBindTexture(GL_TEXTURE_2D, g_state.texture);
    if (g_state.frame_dirty) {
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
        const bool realloc_tex =
            (g_state.tex_width != g_state.frame_width) ||
            (g_state.tex_height != g_state.frame_height) ||
            (g_state.tex_gl_format != g_state.frame_gl_format) ||
            (g_state.tex_gl_type != g_state.frame_gl_type);
        if (realloc_tex) {
            glTexImage2D(
                GL_TEXTURE_2D, 0, static_cast<GLint>(g_state.frame_gl_format),
                static_cast<GLsizei>(g_state.frame_width),
                static_cast<GLsizei>(g_state.frame_height),
                0, g_state.frame_gl_format, g_state.frame_gl_type,
                g_state.video_buffer.data());
            g_state.tex_width = g_state.frame_width;
            g_state.tex_height = g_state.frame_height;
            g_state.tex_gl_format = g_state.frame_gl_format;
            g_state.tex_gl_type = g_state.frame_gl_type;
        } else {
            glTexSubImage2D(
                GL_TEXTURE_2D, 0, 0, 0,
                static_cast<GLsizei>(g_state.frame_width),
                static_cast<GLsizei>(g_state.frame_height),
                g_state.frame_gl_format, g_state.frame_gl_type,
                g_state.video_buffer.data());
        }
        g_state.frame_dirty = false;
    }

    // 4:3（或核心报告宽高比）居中自适应黑边缩放
    const float target_aspect = (g_state.aspect_ratio > 0.1f) ? g_state.aspect_ratio : (4.0f / 3.0f);
    const int vw = std::max(1, g_state.view_width);
    const int vh = std::max(1, g_state.view_height);
    const float view_aspect = static_cast<float>(vw) / static_cast<float>(vh);
    int out_w = vw;
    int out_h = vh;
    int out_x = 0;
    int out_y = 0;
    if (view_aspect > target_aspect) {
        out_w = static_cast<int>(std::lround(vh * target_aspect));
        out_x = (vw - out_w) / 2;
    } else {
        out_h = static_cast<int>(std::lround(vw / target_aspect));
        out_y = (vh - out_h) / 2;
    }
    glViewport(out_x, out_y, out_w, out_h);

    static const GLfloat kPos[] = {
        -1.0f, -1.0f,
         1.0f, -1.0f,
        -1.0f,  1.0f,
         1.0f,  1.0f,
    };
    static const GLfloat kUv[] = {
        0.0f, 1.0f,
        1.0f, 1.0f,
        0.0f, 0.0f,
        1.0f, 0.0f,
    };

    glUseProgram(g_state.program);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, g_state.texture);
    glUniform1i(g_state.uni_tex, 0);

    glEnableVertexAttribArray(static_cast<GLuint>(g_state.attr_pos));
    glVertexAttribPointer(static_cast<GLuint>(g_state.attr_pos), 2, GL_FLOAT, GL_FALSE, 0, kPos);
    glEnableVertexAttribArray(static_cast<GLuint>(g_state.attr_uv));
    glVertexAttribPointer(static_cast<GLuint>(g_state.attr_uv), 2, GL_FLOAT, GL_FALSE, 0, kUv);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
    glDisableVertexAttribArray(static_cast<GLuint>(g_state.attr_pos));
    glDisableVertexAttribArray(static_cast<GLuint>(g_state.attr_uv));
}

JNIEXPORT void JNICALL
Java_com_duskport_shell_Ps1LibretroBridge_nativeGlRelease(JNIEnv* /*env*/, jobject /*thiz*/) {
    std::lock_guard<std::mutex> lock(g_state.video_mutex);
    if (g_state.texture) {
        glDeleteTextures(1, &g_state.texture);
        g_state.texture = 0;
    }
    if (g_state.program) {
        glDeleteProgram(g_state.program);
        g_state.program = 0;
    }
    g_state.tex_width = 0;
    g_state.tex_height = 0;
}

} // extern "C"
