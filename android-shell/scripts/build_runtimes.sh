#!/usr/bin/env bash
# DuskPort 开源视觉小说运行时底座可审计源码编译脚本
# 支持编译 krkrsdl2、OnscripterYuri (ONScripter-Jh Android 分支) 与 PCSX-ReARMed libretro + DuskPort PS1 JNI 桥接库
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

inspect_and_checksum_dir() {
  local target_dir="$1"
  echo ">>> 核查原生库架构与动态依赖 ($target_dir)..."
  local readelf_bin=""
  readelf_bin="$(find "$ANDROID_NDK_HOME/toolchains/llvm/prebuilt" -name "llvm-readelf" -type f -print -quit || true)"
  local so_files=()
  while IFS= read -r f; do
    so_files+=("$f")
  done < <(find "$target_dir" -maxdepth 1 -name "*.so" -type f | sort)

  if [[ "${#so_files[@]}" -eq 0 ]]; then
    echo "错误：$target_dir 下未找到任何 .so 文件。" >&2
    exit 1
  fi

  for so in "${so_files[@]}"; do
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
    sha256sum *.so > SHA256SUMS.txt
  )
  cat "$target_dir/SHA256SUMS.txt"
}

build_krkrsdl2() {
  echo ">>> 构建 krkrsdl2 ($ABI)..."
  local repo="$WORK_DIR/krkrsdl2"
  if [[ ! -d "$repo" ]]; then
    git clone --depth 1 --recurse-submodules https://github.com/krkrsdl2/krkrsdl2.git "$repo"
  fi
  git -C "$repo" submodule update --init --recursive
  cmake -S "$repo" -B "$repo/build-$ABI" -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$ABI" \
    -DANDROID_PLATFORM=android-24 \
    -DANDROID_STL=c++_static \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    -DHAVE_GCC_WDECLARATION_AFTER_STATEMENT=OFF \
    -DHAVE_GCC_WERROR_DECLARATION_AFTER_STATEMENT=OFF
  cmake --build "$repo/build-$ABI" --parallel

  local target_dir="$OUT_DIR/kirikiri2/$ABI"
  mkdir -p "$target_dir"

  # krkrsdl2 在 Android 平台默认将主库 OUTPUT_NAME 设为 "main" (libmain.so)，并动态链接 libSDL2.so
  local main_so=""
  main_so="$(find "$repo/build-$ABI" -maxdepth 3 \( -name "libkrkrsdl2*.so" -o -name "libmain.so" \) -type f -print -quit || true)"
  if [[ -z "$main_so" || ! -s "$main_so" ]]; then
    echo "错误：未在 $repo/build-$ABI 下找到 libmain.so 或 libkrkrsdl2*.so。" >&2
    find "$repo/build-$ABI" -name "*.so" -ls >&2 || true
    exit 1
  fi
  cp -f "$main_so" "$target_dir/libkrkrsdl2.so"

  local sdl_so=""
  sdl_so="$(find "$repo/build-$ABI" -name "libSDL2.so" -type f -print -quit || true)"
  if [[ -n "$sdl_so" && -s "$sdl_so" ]]; then
    cp -f "$sdl_so" "$target_dir/libSDL2.so"
  fi

  test -s "$target_dir/libkrkrsdl2.so"
  inspect_and_checksum_dir "$target_dir"
}

build_onscripter() {
  echo ">>> 构建 OnscripterYuri / ONScripter-Jh Android ($ABI)..."
  local repo="$WORK_DIR/OnscripterYuri"
  if [[ ! -d "$repo" ]]; then
    git clone --depth 1 https://github.com/YuriSizuku/OnscripterYuri.git "$repo"
  fi

  # 复用上游 script/_fetch.sh 拉取经声明的开源第三方依赖源码 (bzip2 / lua / SDL2 系列)
  sed -i 's/\r$//' "$repo"/script/*.sh
  (
    set +u
    cd "$repo/script"
    CMAKELISTS_PATH="$repo"
    # shellcheck disable=SC1091
    source ./_fetch.sh
    prepare_port() {
      if [[ -f "$1/external/download.sh" ]]; then
        sed -i 's/\r$//' "$1/external/download.sh"
        chmod +x "$1/external/download.sh"
        (cd "$1" && bash ./external/download.sh)
      fi
    }
    fetch_bz2 && prepare_port "$BZ2_SRC"
    fetch_lua && prepare_port "$LUA_SRC"
    fetch_sdl2 && prepare_port "$SDL2_SRC"
    fetch_sdl2_image && prepare_port "$SDL2_IMAGE_SRC"
    fetch_sdl2_ttf && prepare_port "$SDL2_TTF_SRC"
    fetch_sdl2_mixer && prepare_port "$SDL2_MIXER_SRC"
  )
  ls -la "$repo/thirdparty/port" "$repo/thirdparty/port/SDL2_image-2.6.3/external"

  rm -rf "$repo/build_android" "$repo/build-$ABI"
  cmake -S "$repo/src/onsyuri_android/app/cpp" -B "$repo/build-$ABI" -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$ABI" \
    -DANDROID_PLATFORM=android-24 \
    -DANDROID_STL=c++_static \
    -DANDROID_ARM_NEON=TRUE \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    -DHAVE_GCC_WDECLARATION_AFTER_STATEMENT=OFF \
    -DHAVE_GCC_WERROR_DECLARATION_AFTER_STATEMENT=OFF \
    -Wno-dev
  cmake --build "$repo/build-$ABI" --parallel

  local target_dir="$OUT_DIR/nscripter/$ABI"
  mkdir -p "$target_dir"

  local ons_so=""
  ons_so="$(find "$repo/build-$ABI" "$repo/build_android" -name "libonsyuri.so" -o -name "libonscripter*.so" 2>/dev/null | head -n 1 || true)"
  if [[ -z "$ons_so" || ! -s "$ons_so" ]]; then
    echo "错误：未找到编译产出的 libonsyuri.so / libonscripter*.so。" >&2
    find "$repo/build-$ABI" "$repo/build_android" -name "*.so" -ls >&2 || true
    exit 1
  fi
  cp -f "$ons_so" "$target_dir/libonscripter.so"

  # 同目录收齐其 DT_NEEDED 依赖动态库，确保 Android 壳层运行时零缺库
  for dep in libSDL2.so libSDL2_image.so libSDL2_ttf.so libSDL2_mixer.so libjpeg.so liblua.so libbz2.so; do
    local dep_so=""
    dep_so="$(find "$repo/build-$ABI" "$repo/build_android" -name "$dep" -type f 2>/dev/null | head -n 1 || true)"
    if [[ -n "$dep_so" && -s "$dep_so" ]]; then
      cp -f "$dep_so" "$target_dir/$dep"
    fi
  done

  test -s "$target_dir/libonscripter.so"
  inspect_and_checksum_dir "$target_dir"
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
  inspect_and_checksum_dir "$target_dir"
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
