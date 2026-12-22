#ifndef DUSKPORT_LIBRETRO_H
#define DUSKPORT_LIBRETRO_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RETRO_API_VERSION 1

#define RETRO_DEVICE_NONE         0
#define RETRO_DEVICE_JOYPAD       1
#define RETRO_DEVICE_MOUSE        2
#define RETRO_DEVICE_KEYBOARD     3
#define RETRO_DEVICE_LIGHTGUN     4
#define RETRO_DEVICE_ANALOG       5
#define RETRO_DEVICE_POINTER      6

#define RETRO_DEVICE_ID_JOYPAD_B        0
#define RETRO_DEVICE_ID_JOYPAD_Y        1
#define RETRO_DEVICE_ID_JOYPAD_SELECT   2
#define RETRO_DEVICE_ID_JOYPAD_START    3
#define RETRO_DEVICE_ID_JOYPAD_UP       4
#define RETRO_DEVICE_ID_JOYPAD_DOWN     5
#define RETRO_DEVICE_ID_JOYPAD_LEFT     6
#define RETRO_DEVICE_ID_JOYPAD_RIGHT    7
#define RETRO_DEVICE_ID_JOYPAD_A        8
#define RETRO_DEVICE_ID_JOYPAD_X        9
#define RETRO_DEVICE_ID_JOYPAD_L        10
#define RETRO_DEVICE_ID_JOYPAD_R        11
#define RETRO_DEVICE_ID_JOYPAD_L2       12
#define RETRO_DEVICE_ID_JOYPAD_R2       13
#define RETRO_DEVICE_ID_JOYPAD_L3       14
#define RETRO_DEVICE_ID_JOYPAD_R3       15
#define RETRO_DEVICE_ID_JOYPAD_MASK     256

#define RETRO_MEMORY_SAVE_RAM 0
#define RETRO_MEMORY_RTC      1
#define RETRO_MEMORY_SYSTEM_RAM 2
#define RETRO_MEMORY_VIDEO_RAM  3

#define RETRO_PIXEL_FORMAT_0RGB1555 0
#define RETRO_PIXEL_FORMAT_XRGB8888 1
#define RETRO_PIXEL_FORMAT_RGB565   2

#define RETRO_ENVIRONMENT_EXPERIMENTAL 0x10000

#define RETRO_ENVIRONMENT_SET_ROTATION                  1
#define RETRO_ENVIRONMENT_GET_OVERSCAN                  2
#define RETRO_ENVIRONMENT_GET_CAN_DUPE                  3
#define RETRO_ENVIRONMENT_SET_MESSAGE                   6
#define RETRO_ENVIRONMENT_SHUTDOWN                      7
#define RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL         8
#define RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY          9
#define RETRO_ENVIRONMENT_SET_PIXEL_FORMAT              10
#define RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS         11
#define RETRO_ENVIRONMENT_SET_KEYBOARD_CALLBACK         12
#define RETRO_ENVIRONMENT_SET_DISK_CONTROL_INTERFACE    13
#define RETRO_ENVIRONMENT_SET_HW_RENDER                 14
#define RETRO_ENVIRONMENT_GET_VARIABLE                  15
#define RETRO_ENVIRONMENT_SET_VARIABLES                 16
#define RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE           17
#define RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME           18
#define RETRO_ENVIRONMENT_GET_LIBRETRO_PATH             19
#define RETRO_ENVIRONMENT_SET_FRAME_TIME_CALLBACK       21
#define RETRO_ENVIRONMENT_SET_AUDIO_CALLBACK            22
#define RETRO_ENVIRONMENT_GET_RUMBLE_INTERFACE          23
#define RETRO_ENVIRONMENT_GET_INPUT_DEVICE_CAPABILITIES 24
#define RETRO_ENVIRONMENT_GET_SENSOR_INTERFACE          (25 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_LOG_INTERFACE             27
#define RETRO_ENVIRONMENT_GET_PERF_INTERFACE            28
#define RETRO_ENVIRONMENT_GET_LOCATION_INTERFACE        29
#define RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY     30
#define RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY            31
#define RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO            32
#define RETRO_ENVIRONMENT_SET_PROC_ADDRESS_CALLBACK     33
#define RETRO_ENVIRONMENT_SET_SUBSYSTEM_INFO            34
#define RETRO_ENVIRONMENT_SET_CONTROLLER_INFO           35
#define RETRO_ENVIRONMENT_SET_MEMORY_MAPS               (36 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_SET_GEOMETRY                  37
#define RETRO_ENVIRONMENT_GET_USERNAME                  38
#define RETRO_ENVIRONMENT_GET_LANGUAGE                  39
#define RETRO_ENVIRONMENT_GET_VFS_INTERFACE             (45 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_LED_INTERFACE             (46 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE        (47 | RETRO_ENVIRONMENT_EXPERIMENTAL)
#define RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION      52
#define RETRO_ENVIRONMENT_SET_CORE_OPTIONS              53
#define RETRO_ENVIRONMENT_SET_CORE_OPTIONS_INTL         54
#define RETRO_ENVIRONMENT_SET_CORE_OPTIONS_DISPLAY      55
#define RETRO_ENVIRONMENT_GET_DISK_CONTROL_INTERFACE_VERSION 57
#define RETRO_ENVIRONMENT_SET_DISK_CONTROL_EXT_INTERFACE 58
#define RETRO_ENVIRONMENT_SET_AUDIO_BUFFER_STATUS_CALLBACK 62

#define RETRO_LOG_DEBUG 0
#define RETRO_LOG_INFO  1
#define RETRO_LOG_WARN  2
#define RETRO_LOG_ERROR 3

/* VFS API constants (aligned with libretro.h v1..v3) */
#define RETRO_VFS_FILE_ACCESS_READ            (1 << 0)
#define RETRO_VFS_FILE_ACCESS_WRITE           (1 << 1)
#define RETRO_VFS_FILE_ACCESS_READ_WRITE      (RETRO_VFS_FILE_ACCESS_READ | RETRO_VFS_FILE_ACCESS_WRITE)
#define RETRO_VFS_FILE_ACCESS_UPDATE_EXISTING (1 << 2)

#define RETRO_VFS_FILE_ACCESS_HINT_NONE              0
#define RETRO_VFS_FILE_ACCESS_HINT_FREQUENT_ACCESS   (1 << 0)
#define RETRO_VFS_FILE_ACCESS_HINT_SEQUENTIAL_BULK   (1 << 1)

#define RETRO_VFS_SEEK_POSITION_START    0
#define RETRO_VFS_SEEK_POSITION_CURRENT  1
#define RETRO_VFS_SEEK_POSITION_END      2

#define RETRO_VFS_STAT_IS_VALID               (1 << 0)
#define RETRO_VFS_STAT_IS_DIRECTORY           (1 << 1)
#define RETRO_VFS_STAT_IS_CHARACTER_SPECIAL   (1 << 2)

struct retro_vfs_file_handle;
struct retro_vfs_dir_handle;

typedef const char *(*retro_vfs_get_path_t)(struct retro_vfs_file_handle *stream);
typedef struct retro_vfs_file_handle *(*retro_vfs_open_t)(const char *path, unsigned mode, unsigned hints);
typedef int (*retro_vfs_close_t)(struct retro_vfs_file_handle *stream);
typedef int64_t (*retro_vfs_size_t)(struct retro_vfs_file_handle *stream);
typedef int64_t (*retro_vfs_truncate_t)(struct retro_vfs_file_handle *stream, int64_t length);
typedef int64_t (*retro_vfs_tell_t)(struct retro_vfs_file_handle *stream);
typedef int64_t (*retro_vfs_seek_t)(struct retro_vfs_file_handle *stream, int64_t offset, int seek_position);
typedef int64_t (*retro_vfs_read_t)(struct retro_vfs_file_handle *stream, void *s, uint64_t len);
typedef int64_t (*retro_vfs_write_t)(struct retro_vfs_file_handle *stream, const void *s, uint64_t len);
typedef int (*retro_vfs_flush_t)(struct retro_vfs_file_handle *stream);
typedef int (*retro_vfs_remove_t)(const char *path);
typedef int (*retro_vfs_rename_t)(const char *old_path, const char *new_path);
typedef int (*retro_vfs_stat_t)(const char *path, int32_t *size);
typedef int (*retro_vfs_mkdir_t)(const char *dir);
typedef struct retro_vfs_dir_handle *(*retro_vfs_opendir_t)(const char *dir, bool include_hidden);
typedef bool (*retro_vfs_readdir_t)(struct retro_vfs_dir_handle *dirstream);
typedef const char *(*retro_vfs_dirent_get_name_t)(struct retro_vfs_dir_handle *dirstream);
typedef bool (*retro_vfs_dirent_is_dir_t)(struct retro_vfs_dir_handle *dirstream);
typedef int (*retro_vfs_closedir_t)(struct retro_vfs_dir_handle *dirstream);

struct retro_vfs_interface {
    /* VFS API v1 */
    retro_vfs_get_path_t get_path;
    retro_vfs_open_t open;
    retro_vfs_close_t close;
    retro_vfs_size_t size;
    retro_vfs_tell_t tell;
    retro_vfs_seek_t seek;
    retro_vfs_read_t read;
    retro_vfs_write_t write;
    retro_vfs_flush_t flush;
    retro_vfs_remove_t remove;
    retro_vfs_rename_t rename;
    /* VFS API v2 */
    retro_vfs_truncate_t truncate;
    /* VFS API v3 */
    retro_vfs_stat_t stat;
    retro_vfs_mkdir_t mkdir;
    retro_vfs_opendir_t opendir;
    retro_vfs_readdir_t readdir;
    retro_vfs_dirent_get_name_t dirent_get_name;
    retro_vfs_dirent_is_dir_t dirent_is_dir;
    retro_vfs_closedir_t closedir;
};

struct retro_vfs_interface_info {
    uint32_t required_interface_version;
    struct retro_vfs_interface *iface;
};

struct retro_system_info {
    const char *library_name;
    const char *library_version;
    const char *valid_extensions;
    bool need_fullpath;
    bool block_extract;
};

struct retro_game_geometry {
    unsigned base_width;
    unsigned base_height;
    unsigned max_width;
    unsigned max_height;
    float aspect_ratio;
};

struct retro_system_timing {
    double fps;
    double sample_rate;
};

struct retro_system_av_info {
    struct retro_game_geometry geometry;
    struct retro_system_timing timing;
};

struct retro_game_info {
    const char *path;
    const void *data;
    size_t size;
    const char *meta;
};

struct retro_variable {
    const char *key;
    const char *value;
};

typedef void (*retro_log_printf_t)(int level, const char *fmt, ...);

struct retro_log_callback {
    retro_log_printf_t log;
};

typedef bool (*retro_environment_t)(unsigned cmd, void *data);
typedef void (*retro_video_refresh_t)(const void *data, unsigned width, unsigned height, size_t pitch);
typedef void (*retro_audio_sample_t)(int16_t left, int16_t right);
typedef size_t (*retro_audio_sample_batch_t)(const int16_t *data, size_t frames);
typedef void (*retro_input_poll_t)(void);
typedef int16_t (*retro_input_state_t)(unsigned port, unsigned device, unsigned index, unsigned id);

typedef unsigned (*retro_api_version_fn)(void);
typedef void (*retro_init_fn)(void);
typedef void (*retro_deinit_fn)(void);
typedef void (*retro_set_environment_fn)(retro_environment_t);
typedef void (*retro_set_video_refresh_fn)(retro_video_refresh_t);
typedef void (*retro_set_audio_sample_fn)(retro_audio_sample_t);
typedef void (*retro_set_audio_sample_batch_fn)(retro_audio_sample_batch_t);
typedef void (*retro_set_input_poll_fn)(retro_input_poll_t);
typedef void (*retro_set_input_state_fn)(retro_input_state_t);
typedef void (*retro_set_controller_port_device_fn)(unsigned port, unsigned device);
typedef void (*retro_get_system_info_fn)(struct retro_system_info *info);
typedef void (*retro_get_system_av_info_fn)(struct retro_system_av_info *info);
typedef bool (*retro_load_game_fn)(const struct retro_game_info *game);
typedef void (*retro_unload_game_fn)(void);
typedef void (*retro_run_fn)(void);
typedef void (*retro_reset_fn)(void);
typedef size_t (*retro_serialize_size_fn)(void);
typedef bool (*retro_serialize_fn)(void *data, size_t size);
typedef bool (*retro_unserialize_fn)(const void *data, size_t size);
typedef void *(*retro_get_memory_data_fn)(unsigned id);
typedef size_t (*retro_get_memory_size_fn)(unsigned id);

#ifdef __cplusplus
}
#endif

#endif
