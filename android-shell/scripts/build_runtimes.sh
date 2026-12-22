#!/usr/bin/env bash
# DuskPort 开源视觉小说运行时底座可审计源码编译脚本
# 支持编译 krkrsdl2、ONScripter-Jh 与 PCSX-ReARMed libretro + DuskPort PS1 JNI 桥接库
set -euo pipefail

ENGINE="${1:-all}"
ABI="${2:-arm64-v8a}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SHELL_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
WORK_DIR="${WORK_DIR:-$(pwd)/runtime_build}"
OUT_DIR="${OUT_DIR:-$SHELL_DIR/prebuilt_jniLibs}"

if [[ -z "${ANDROID_NDK_HOME:-}" ]]; then
  echo "错误：请先设置 ANDROID_NDK_HOME 环境变量（建议 NDK r26+）。" >&2
  exit 1
fi

mkdir -p "$WORK_DIR" "$OUT_DIR"

build_krkrsdl2() {
  echo ">>> 构建 krkrsdl2 ($ABI)..."
  local repo="$WORK_DIR/krkrsdl2"
  if [[ ! -d "$repo" ]]; then
    git clone --depth 1 --recurse-submodules https://github.com/krkrsdl2/krkrsdl2.git "$repo"
  fi
  cmake -S "$repo" -B "$repo/build-$ABI" -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$ABI" \
    -DANDROID_PLATFORM=android-24 \
    -DCMAKE_BUILD_TYPE=Release
  cmake --build "$repo/build-$ABI" --parallel
  mkdir -p "$OUT_DIR/kirikiri2/$ABI"
  find "$repo/build-$ABI" -name "libkrkrsdl2*.so" -exec cp -f {} "$OUT_DIR/kirikiri2/$ABI/libkrkrsdl2.so" \;
}

build_onscripter() {
  echo ">>> 构建 ONScripter-Jh ($ABI)..."
  local repo="$WORK_DIR/ONScripter-Jh"
  if [[ ! -d "$repo" ]]; then
    git clone --depth 1 https://github.com/jh10001/ONScripter-Jh.git "$repo"
  fi
  if [[ -f "$repo/CMakeLists.txt" ]]; then
    cmake -S "$repo" -B "$repo/build-$ABI" -G Ninja \
      -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake" \
      -DANDROID_ABI="$ABI" \
      -DANDROID_PLATFORM=android-24 \
      -DCMAKE_BUILD_TYPE=Release
    cmake --build "$repo/build-$ABI" --parallel
    mkdir -p "$OUT_DIR/nscripter/$ABI"
    find "$repo/build-$ABI" -name "libonscripter*.so" -exec cp -f {} "$OUT_DIR/nscripter/$ABI/libonscripter.so" \;
  else
    echo "提示：请在 Android Studio 打开 $repo 中的 Android 工程完成依赖同步并导出 .so。" >&2
  fi
}

build_ps1_bridge() {
  echo ">>> 构建 DuskPort PS1 JNI 桥接库 libduskport_libretro_bridge.so ($ABI)..."
  local src_dir="$SHELL_DIR/native/ps1_bridge"
  local build_dir="$WORK_DIR/ps1_bridge-$ABI"
  if [[ ! -f "$src_dir/CMakeLists.txt" ]]; then
    echo "错误：未找到 $src_dir/CMakeLists.txt" >&2
    exit 1
  fi
  cmake -S "$src_dir" -B "$build_dir" -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$ABI" \
    -DANDROID_PLATFORM=android-24 \
    -DANDROID_STL=c++_static \
    -DCMAKE_BUILD_TYPE=Release
  cmake --build "$build_dir" --parallel
  mkdir -p "$OUT_DIR/ps1/$ABI"
  cp -f "$build_dir/libduskport_libretro_bridge.so" "$OUT_DIR/ps1/$ABI/libduskport_libretro_bridge.so"
  test -s "$OUT_DIR/ps1/$ABI/libduskport_libretro_bridge.so"
}

build_ps1() {
  echo ">>> 构建 PCSX-ReARMed libretro ($ABI，内置开源 HLE BIOS)..."
  local repo="$WORK_DIR/pcsx_rearmed"
  if [[ ! -d "$repo" ]]; then
    git clone --depth 1 --recurse-submodules https://github.com/libretro/pcsx_rearmed.git "$repo"
  fi
  local jni_dir="$repo/jni"
  if [[ ! -d "$jni_dir" || ! -x "$ANDROID_NDK_HOME/ndk-build" ]]; then
    echo "错误：未检测到 ndk-build 或 $jni_dir，请使用 NDK r26+ 执行构建。" >&2
    exit 1
  fi
  "$ANDROID_NDK_HOME/ndk-build" -C "$jni_dir" APP_ABI="$ABI" APP_PLATFORM=android-24 -j"$(nproc || echo 2)"

  local target_dir="$OUT_DIR/ps1/$ABI"
  mkdir -p "$target_dir"
  local built_so=""
  if [[ -s "$repo/libs/$ABI/libretro.so" ]]; then
    built_so="$repo/libs/$ABI/libretro.so"
  else
    built_so="$(find "$repo/libs/$ABI" -maxdepth 1 -name "libpcsx_rearmed*.so" -print -quit || true)"
  fi
  if [[ -z "$built_so" || ! -s "$built_so" ]]; then
    echo "错误：ndk-build 未在 $repo/libs/$ABI 下生成 libretro.so 或 libpcsx_rearmed*.so。" >&2
    ls -la "$repo/libs/$ABI" 2>&1 || true
    exit 1
  fi
  cp -f "$built_so" "$target_dir/libpcsx_rearmed_libretro_android.so"
  test -s "$target_dir/libpcsx_rearmed_libretro_android.so"

  build_ps1_bridge

  echo ">>> 核查 PS1 原生库架构与动态依赖 ($target_dir)..."
  local readelf_bin=""
  readelf_bin="$(find "$ANDROID_NDK_HOME/toolchains/llvm/prebuilt" -name "llvm-readelf" -type f -print -quit || true)"
  for so in "$target_dir/libpcsx_rearmed_libretro_android.so" "$target_dir/libduskport_libretro_bridge.so"; do
    ls -lh "$so"
    if command -v file >/dev/null 2>&1; then
      file "$so"
    fi
    if [[ -n "$readelf_bin" ]]; then
      "$readelf_bin" -h "$so" | grep -E "Class:|Machine:|Type:" || true
      "$readelf_bin" -d "$so" | grep -E "NEEDED|SONAME" || true
    fi
  done

  (
    cd "$target_dir"
    sha256sum libpcsx_rearmed_libretro_android.so libduskport_libretro_bridge.so > SHA256SUMS.txt
  )
  cat "$target_dir/SHA256SUMS.txt"
}

case "$ENGINE" in
  kirikiri2) build_krkrsdl2 ;;
  nscripter) build_onscripter ;;
  ps1) build_ps1 ;;
  all)
    build_krkrsdl2
    build_onscripter
    build_ps1
    ;;
  *)
    echo "用法：$0 [kirikiri2|nscripter|ps1|all] [arm64-v8a|armeabi-v7a]" >&2
    exit 1
    ;;
esac

echo ">>> 完成。输出目录：$OUT_DIR"
