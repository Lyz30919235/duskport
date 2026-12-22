cmake_minimum_required(VERSION 3.22.1)
project(duskport_libretro_bridge LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_library(duskport_libretro_bridge SHARED
    ps1_bridge.cpp
    ps1_delta.cpp
)

target_include_directories(duskport_libretro_bridge PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
)

target_compile_options(duskport_libretro_bridge PRIVATE
    -O2
    -Wall
    -Wextra
    -Wno-unused-parameter
    -fvisibility=hidden
)

target_link_options(duskport_libretro_bridge PRIVATE
    -Wl,-z,max-page-size=16384
)

target_link_libraries(duskport_libretro_bridge PRIVATE
    log
    dl
    GLESv2
    m
    z
)
