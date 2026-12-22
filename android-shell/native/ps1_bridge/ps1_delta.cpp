#include "ps1_delta.h"

#include <zlib.h>

#include <algorithm>
#include <cstring>
#include <fstream>

namespace duskport {

namespace {

uint32_t read_u32_le(const uint8_t* p) {
    return static_cast<uint32_t>(p[0]) |
           (static_cast<uint32_t>(p[1]) << 8) |
           (static_cast<uint32_t>(p[2]) << 16) |
           (static_cast<uint32_t>(p[3]) << 24);
}

void write_u32_le(uint8_t* p, uint32_t v) {
    p[0] = static_cast<uint8_t>(v & 0xFFu);
    p[1] = static_cast<uint8_t>((v >> 8) & 0xFFu);
    p[2] = static_cast<uint8_t>((v >> 16) & 0xFFu);
    p[3] = static_cast<uint8_t>((v >> 24) & 0xFFu);
}

uint8_t to_bcd(uint32_t v) {
    return static_cast<uint8_t>(((v / 10u) << 4) | (v % 10u));
}

struct Mode2Tables {
    uint32_t edc[256];
    uint8_t ecc_f[256];
    uint8_t ecc_b[256];

    Mode2Tables() {
        for (uint32_t i = 0; i < 256; ++i) {
            uint32_t val = i;
            for (int b = 0; b < 8; ++b) {
                if (val & 1u) {
                    val = (val >> 1) ^ 0xD8018001u;
                } else {
                    val >>= 1;
                }
            }
            edc[i] = val;

            uint8_t j = static_cast<uint8_t>((i << 1) ^ ((i & 0x80u) ? 0x11Du : 0u));
            ecc_f[i] = j;
            ecc_b[i ^ j] = static_cast<uint8_t>(i);
        }
    }
};

const Mode2Tables& get_tables() {
    static const Mode2Tables kTables;
    return kTables;
}

uint32_t calc_edc(const uint8_t* data, size_t len) {
    const auto& tbl = get_tables().edc;
    uint32_t edc = 0;
    for (size_t i = 0; i < len; ++i) {
        edc = (edc >> 8) ^ tbl[(edc ^ data[i]) & 0xFFu];
    }
    return edc;
}

void ecc_write_pq(
    uint8_t* buf,
    size_t major_count,
    size_t minor_count,
    size_t major_mult,
    size_t minor_inc,
    size_t dest_offset) {
    const auto& t = get_tables();
    const size_t size = major_count * minor_count;
    const size_t base = 12;
    for (size_t major = 0; major < major_count; ++major) {
        size_t index = (major >> 1) * major_mult + (major & 1);
        uint8_t ecc_a = 0;
        uint8_t ecc_b = 0;
        for (size_t minor = 0; minor < minor_count; ++minor) {
            uint8_t temp = buf[base + index];
            index += minor_inc;
            if (index >= size) {
                index -= size;
            }
            ecc_a ^= temp;
            ecc_b ^= temp;
            ecc_a = t.ecc_f[ecc_a];
        }
        ecc_a = t.ecc_b[t.ecc_f[ecc_a] ^ ecc_b];
        buf[dest_offset + major] = ecc_a;
        buf[dest_offset + major + major_count] = static_cast<uint8_t>(ecc_a ^ ecc_b);
    }
}

bool read_exact_at(FILE* fp, int64_t offset, uint8_t* dst, size_t len) {
    if (!fp) return false;
#if defined(_WIN32)
    if (_fseeki64(fp, offset, SEEK_SET) != 0) return false;
#else
    if (fseeko(fp, static_cast<off_t>(offset), SEEK_SET) != 0) return false;
#endif
    return std::fread(dst, 1, len, fp) == len;
}

} // namespace

void recompute_mode2_sector(const uint8_t* src_sector, uint32_t dst_lba, uint8_t* dst_sector) {
    if (dst_sector != src_sector) {
        std::memcpy(dst_sector, src_sector, kPs1SectorSize);
    }
    const uint32_t total = dst_lba + 150u;
    const uint32_t m = total / 4500u;
    const uint32_t s = (total / 75u) % 60u;
    const uint32_t f = total % 75u;
    dst_sector[12] = to_bcd(m);
    dst_sector[13] = to_bcd(s);
    dst_sector[14] = to_bcd(f);

    if (dst_sector[15] == 2) {
        const bool is_form2 = (dst_sector[18] & 0x20u) != 0;
        if (!is_form2) {
            uint32_t edc = calc_edc(dst_sector + 16, 2056);
            write_u32_le(dst_sector + 2072, edc);
            uint8_t saved_hdr[4];
            std::memcpy(saved_hdr, dst_sector + 12, 4);
            std::memset(dst_sector + 12, 0, 4);
            ecc_write_pq(dst_sector, 86, 24, 2, 86, 2076);
            ecc_write_pq(dst_sector, 52, 43, 86, 88, 2248);
            std::memcpy(dst_sector + 12, saved_hdr, 4);
        } else {
            const uint8_t* src_edc = src_sector + 2348;
            if (src_edc[0] || src_edc[1] || src_edc[2] || src_edc[3]) {
                uint32_t edc = calc_edc(dst_sector + 16, 2332);
                write_u32_le(dst_sector + 2348, edc);
            } else {
                std::memset(dst_sector + 2348, 0, 4);
            }
        }
    }
}

void Ps1DeltaPatch::clear() {
    loaded_ = false;
    target_sectors_ = 0;
    entries_.clear();
    raw_buf_.clear();
}

bool Ps1DeltaPatch::load_from_file(const std::string& path, std::string* err_out) {
    clear();
    std::ifstream ifs(path, std::ios::binary | std::ios::ate);
    if (!ifs.is_open()) {
        if (err_out) *err_out = "无法打开 DPD1 差分文件: " + path;
        return false;
    }
    const std::streamsize fsz = ifs.tellg();
    if (fsz < 32) {
        if (err_out) *err_out = "DPD1 文件过短";
        return false;
    }
    ifs.seekg(0, std::ios::beg);
    std::vector<uint8_t> data(static_cast<size_t>(fsz));
    if (!ifs.read(reinterpret_cast<char*>(data.data()), fsz)) {
        if (err_out) *err_out = "读取 DPD1 文件失败";
        return false;
    }

    if (std::memcmp(data.data(), "DPD1", 4) != 0) {
        if (err_out) *err_out = "非法 DPD1 magic";
        return false;
    }
    const uint32_t version = read_u32_le(data.data() + 4);
    const uint32_t sec_sz = read_u32_le(data.data() + 8);
    const uint32_t target_sectors = read_u32_le(data.data() + 12);
    const uint32_t entry_count = read_u32_le(data.data() + 16);
    const uint32_t raw_off = read_u32_le(data.data() + 20);
    const uint32_t raw_uncomp = read_u32_le(data.data() + 24);

    if (version != 1 || sec_sz != kPs1SectorSize) {
        if (err_out) *err_out = "不支持的 DPD1 版本或扇区大小";
        return false;
    }
    const size_t expected_off = 32u + static_cast<size_t>(entry_count) * 16u;
    if (raw_off != expected_off || raw_off > data.size()) {
        if (err_out) *err_out = "DPD1 索引表偏移异常";
        return false;
    }

    std::vector<DpdEntry> entries;
    entries.reserve(entry_count);
    uint32_t cursor = 0;
    for (uint32_t i = 0; i < entry_count; ++i) {
        const uint8_t* ep = data.data() + 32u + static_cast<size_t>(i) * 16u;
        DpdEntry e;
        e.dst_lba = read_u32_le(ep + 0);
        e.count = read_u32_le(ep + 4);
        e.kind = read_u32_le(ep + 8);
        e.src_arg = read_u32_le(ep + 12);
        if (e.dst_lba != cursor || e.count == 0) {
            if (err_out) *err_out = "DPD1 entry 覆盖不连续";
            return false;
        }
        if (e.kind == kDpdKindRawPatch) {
            const uint64_t end_off = static_cast<uint64_t>(e.src_arg) +
                                     static_cast<uint64_t>(e.count) * kPs1SectorSize;
            if (end_off > raw_uncomp) {
                if (err_out) *err_out = "DPD1 RAW_PATCH 越界";
                return false;
            }
        }
        entries.push_back(e);
        cursor += e.count;
    }
    if (cursor != target_sectors) {
        if (err_out) *err_out = "DPD1 覆盖总扇区数不匹配";
        return false;
    }

    std::vector<uint8_t> raw_buf;
    if (raw_uncomp > 0) {
        raw_buf.resize(raw_uncomp);
        uLongf dest_len = static_cast<uLongf>(raw_uncomp);
        const int zrc = uncompress(
            raw_buf.data(), &dest_len,
            data.data() + raw_off,
            static_cast<uLong>(data.size() - raw_off));
        if (zrc != Z_OK || dest_len != raw_uncomp) {
            if (err_out) *err_out = "DPD1 zlib 解压失败";
            return false;
        }
    }

    target_sectors_ = target_sectors;
    entries_ = std::move(entries);
    raw_buf_ = std::move(raw_buf);
    loaded_ = true;
    return true;
}

int64_t Ps1DeltaPatch::read_virtual(
    FILE* base_fp,
    int64_t offset,
    uint8_t* dst,
    size_t len,
    uint32_t* cache_lba,
    uint8_t* cache_buf) const {
    if (!loaded_ || !dst || offset < 0) return -1;
    const int64_t total_bytes = virtual_size_bytes();
    if (offset >= total_bytes || len == 0) return 0;

    size_t remain = std::min(len, static_cast<size_t>(total_bytes - offset));
    size_t written = 0;
    int64_t cur = offset;
    uint8_t local_sec[kPs1SectorSize];

    while (remain > 0) {
        const uint32_t lba = static_cast<uint32_t>(cur / static_cast<int64_t>(kPs1SectorSize));
        const size_t in_sec = static_cast<size_t>(cur % static_cast<int64_t>(kPs1SectorSize));
        const size_t take = std::min(remain, kPs1SectorSize - in_sec);

        uint8_t* sec_ptr = cache_buf ? cache_buf : local_sec;
        const bool cache_hit = (cache_lba && cache_buf && *cache_lba == lba);

        if (!cache_hit) {
            auto it = std::upper_bound(
                entries_.begin(), entries_.end(), lba,
                [](uint32_t target, const DpdEntry& e) { return target < e.dst_lba; });
            if (it == entries_.begin()) return -1;
            --it;
            const DpdEntry& e = *it;
            if (lba < e.dst_lba || lba >= e.dst_lba + e.count) return -1;
            const uint32_t rel = lba - e.dst_lba;

            if (e.kind == kDpdKindCopyExact) {
                const int64_t src_off = static_cast<int64_t>(e.src_arg + rel) * static_cast<int64_t>(kPs1SectorSize);
                if (!read_exact_at(base_fp, src_off, sec_ptr, kPs1SectorSize)) return -1;
            } else if (e.kind == kDpdKindCopyShiftRecompute) {
                const int64_t src_off = static_cast<int64_t>(e.src_arg + rel) * static_cast<int64_t>(kPs1SectorSize);
                uint8_t tmp_src[kPs1SectorSize];
                if (!read_exact_at(base_fp, src_off, tmp_src, kPs1SectorSize)) return -1;
                recompute_mode2_sector(tmp_src, lba, sec_ptr);
            } else if (e.kind == kDpdKindRawPatch) {
                const size_t raw_pos = static_cast<size_t>(e.src_arg) +
                                       static_cast<size_t>(rel) * kPs1SectorSize;
                std::memcpy(sec_ptr, raw_buf_.data() + raw_pos, kPs1SectorSize);
            } else {
                return -1;
            }
            if (cache_lba && cache_buf) {
                *cache_lba = lba;
            }
        }

        std::memcpy(dst + written, sec_ptr + in_sec, take);
        written += take;
        cur += static_cast<int64_t>(take);
        remain -= take;
    }
    return static_cast<int64_t>(written);
}

} // namespace duskport
