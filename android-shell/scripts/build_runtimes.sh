#!/usr/bin/env bash
# DuskPort 开源视觉小说运行时底座可审计源码编译脚本
# 支持编译 krkrsdl2/krkrsdl2 与 jh10001/ONScripter-Jh 为 Android arm64-v8a / armeabi-v7a .so
set -euo pipefail

ENGINE="${1:-all}"
ABI="${2:-arm64-v8a}"
WORK_DIR="${WORK_DIR:-$(pwd)/runtime_build}"
OUT_DIR="${OUT_DIR:-$(cd "$(dirname "$0")/.." && pwd)/prebuilt_jniLibs}"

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

build_ps1() {
  echo ">>> 构建 PCSX-ReARMed libretro ($ABI，内置开源 HLE BIOS)..."
  local repo="$WORK_DIR/pcsx_rearmed"
  if [[ ! -d "$repo" ]]; then
    git clone --depth 1 https://github.com/libretro/pcsx_rearmed.git "$repo"
  fi
  local jni_dir="$repo/jni"
  if [[ -d "$jni_dir" && -x "$ANDROID_NDK_HOME/ndk-build" ]]; then
    "$ANDROID_NDK_HOME/ndk-build" -C "$jni_dir" APP_ABI="$ABI" -j"$(nproc || echo 2)"
    mkdir -p "$OUT_DIR/ps1/$ABI"
    find "$repo/libs/$ABI" -name "libpcsx_rearmed*.so" -exec cp -f {} "$OUT_DIR/ps1/$ABI/libpcsx_rearmed_libretro_android.so" \;
  else
    echo "提示：未检测到 ndk-build 或 jni 目录，请使用 NDK r26+ 执行构建。" >&2
  fi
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
