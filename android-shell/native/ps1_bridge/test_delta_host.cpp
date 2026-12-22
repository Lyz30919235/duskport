#include "ps1_delta.h"

#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

static void write_u32_le(uint8_t* p, uint32_t v) {
    p[0] = static_cast<uint8_t>(v & 0xFFu);
    p[1] = static_cast<uint8_t>((v >> 8) & 0xFFu);
    p[2] = static_cast<uint8_t>((v >> 16) & 0xFFu);
    p[3] = static_cast<uint8_t>((v >> 24) & 0xFFu);
}

int main() {
    using namespace duskport;

    // 1. 测试 Mode2 Form1 移位重算（MSF 更新，Payload/EDC/ECC 保持一致）
    std::vector<uint8_t> sec(kPs1SectorSize, 0);
    sec[0] = 0x00;
    std::memset(sec.data() + 1, 0xFF, 10);
    sec[11] = 0x00;
    sec[15] = 0x02;
    sec[16] = 0x00; sec[17] = 0x00; sec[18] = 0x08; sec[19] = 0x00;
    sec[20] = 0x00; sec[21] = 0x00; sec[22] = 0x08; sec[23] = 0x00;
    for (size_t i = 0; i < 2048; ++i) {
        sec[24 + i] = static_cast<uint8_t>((i * 13 + 7) & 0xFFu);
    }

    std::vector<uint8_t> s0(kPs1SectorSize, 0);
    std::vector<uint8_t> s1(kPs1SectorSize, 0);
    recompute_mode2_sector(sec.data(), 0, s0.data());
    recompute_mode2_sector(sec.data(), 321, s1.data());
    // 0 -> MSF (00, 02, 00); 321 -> 471 -> 0m 6s 21f -> BCD (0x00, 0x06, 0x21)
    assert(s0[12] == 0x00 && s0[13] == 0x02 && s0[14] == 0x00);
    assert(s1[12] == 0x00 && s1[13] == 0x06 && s1[14] == 0x21);
    assert(std::memcmp(s0.data() + 2072, s1.data() + 2072, 280) == 0);

    // 2. 构造合成 DPD1 文件（无 raw 负载，1 exact + 1 shift），验证非对齐跨扇区读取
    const char* zh_path = "/tmp/duskport_test_zh.bin";
    const char* dpd_path = "/tmp/duskport_test.dpd";
    {
        FILE* f = std::fopen(zh_path, "wb");
        assert(f != nullptr);
        assert(std::fwrite(s0.data(), 1, kPs1SectorSize, f) == kPs1SectorSize);
        assert(std::fwrite(s0.data(), 1, kPs1SectorSize, f) == kPs1SectorSize);
        std::fclose(f);
    }
    {
        uint8_t hdr[32] = {};
        std::memcpy(hdr, "DPD1", 4);
        write_u32_le(hdr + 4, 1);              // version
        write_u32_le(hdr + 8, kPs1SectorSize); // sector size
        write_u32_le(hdr + 12, 2);             // target_sectors
        write_u32_le(hdr + 16, 2);             // entry_count
        write_u32_le(hdr + 20, 64);            // raw_payload_offset
        write_u32_le(hdr + 24, 0);             // raw_uncompressed_bytes
        uint8_t e0[16] = {};
        write_u32_le(e0 + 0, 0);
        write_u32_le(e0 + 4, 1);
        write_u32_le(e0 + 8, kDpdKindCopyExact);
        write_u32_le(e0 + 12, 0);
        uint8_t e1[16] = {};
        write_u32_le(e1 + 0, 1);
        write_u32_le(e1 + 4, 1);
        write_u32_le(e1 + 8, kDpdKindCopyShiftRecompute);
        write_u32_le(e1 + 12, 1);
        FILE* f = std::fopen(dpd_path, "wb");
        assert(f != nullptr);
        assert(std::fwrite(hdr, 1, 32, f) == 32);
        assert(std::fwrite(e0, 1, 16, f) == 16);
        assert(std::fwrite(e1, 1, 16, f) == 16);
        std::fclose(f);
    }

    Ps1DeltaPatch patch;
    std::string err;
    assert(patch.load_from_file(dpd_path, &err));
    assert(patch.virtual_size_bytes() == static_cast<int64_t>(2 * kPs1SectorSize));

    FILE* base_fp = std::fopen(zh_path, "rb");
    assert(base_fp != nullptr);
    uint8_t out_buf[kPs1SectorSize * 2];
    uint32_t cache_lba = 0xFFFFFFFFu;
    uint8_t cache_buf[kPs1SectorSize];
    int64_t n = patch.read_virtual(base_fp, 100, out_buf, kPs1SectorSize + 200, &cache_lba, cache_buf);
    assert(n == static_cast<int64_t>(kPs1SectorSize + 200));
    std::vector<uint8_t> expect1(kPs1SectorSize, 0);
    recompute_mode2_sector(s0.data(), 1, expect1.data());
    assert(std::memcmp(out_buf, s0.data() + 100, kPs1SectorSize - 100) == 0);
    assert(std::memcmp(out_buf + (kPs1SectorSize - 100), expect1.data(), 300) == 0);
    std::fclose(base_fp);
    std::remove(zh_path);
    std::remove(dpd_path);
    std::puts("test_delta_host PASSED");
    return 0;
}
