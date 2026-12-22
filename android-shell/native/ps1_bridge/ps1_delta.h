#ifndef DUSKPORT_PS1_DELTA_H
#define DUSKPORT_PS1_DELTA_H

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

namespace duskport {

constexpr size_t kPs1SectorSize = 2352;
constexpr uint32_t kDpdKindCopyExact = 0;
constexpr uint32_t kDpdKindCopyShiftRecompute = 1;
constexpr uint32_t kDpdKindRawPatch = 2;

struct DpdEntry {
    uint32_t dst_lba = 0;
    uint32_t count = 0;
    uint32_t kind = 0;
    uint32_t src_arg = 0;
};

void recompute_mode2_sector(const uint8_t* src_sector, uint32_t dst_lba, uint8_t* dst_sector);

class Ps1DeltaPatch {
public:
    bool load_from_file(const std::string& path, std::string* err_out = nullptr);
    void clear();

    bool is_loaded() const { return loaded_; }
    uint32_t target_sectors() const { return target_sectors_; }
    int64_t virtual_size_bytes() const {
        return static_cast<int64_t>(target_sectors_) * static_cast<int64_t>(kPs1SectorSize);
    }

    // 支持任意非对齐偏移与跨扇区读取，线程调用方负责保证 base_fp 与缓存隔离（可在调用侧传缓存对象）
    int64_t read_virtual(
        FILE* base_fp,
        int64_t offset,
        uint8_t* dst,
        size_t len,
        uint32_t* cache_lba = nullptr,
        uint8_t* cache_buf = nullptr) const;

private:
    bool loaded_ = false;
    uint32_t target_sectors_ = 0;
    std::vector<DpdEntry> entries_;
    std::vector<uint8_t> raw_buf_;
};

} // namespace duskport

#endif
