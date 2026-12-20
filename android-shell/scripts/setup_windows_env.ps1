# DuskPort Windows 环境引导脚本（PowerShell 5.1 兼容）
# 用于检查并通过 winget / Android sdkmanager 合规安装可选工具与 Android SDK/NDK

$ErrorActionPreference = "Continue"

Write-Host "=== DuskPort 本机开发环境检查 ===" -ForegroundColor Cyan

$checks = @(
    @{ Name = "python"; Hint = "winget install Python.Python.3.13" },
    @{ Name = "git";    Hint = "winget install Git.Git" },
    @{ Name = "java";   Hint = "winget install EclipseAdoptium.Temurin.21.JDK" },
    @{ Name = "aria2c"; Hint = "winget install aria2.aria2（合规直链多线程断点续传）" },
    @{ Name = "7z";     Hint = "winget install 7zip.7zip（解压 .7z/.rar/分卷归档）" },
    @{ Name = "cmake";  Hint = "winget install Kitware.CMake（本机编译 C++ 运行时用）" },
    @{ Name = "ninja";  Hint = "winget install Ninja-build.Ninja（本机编译 C++ 运行时用）" }
)

foreach ($item in $checks) {
    $cmd = Get-Command $item.Name -ErrorAction SilentlyContinue
    if ($cmd) {
        Write-Host "[已就绪] $($item.Name) -> $($cmd.Source)" -ForegroundColor Green
    } else {
        Write-Host "[缺失]   $($item.Name) | 建议安装：$($item.Hint)" -ForegroundColor Yellow
    }
}

$sdkRoot = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { $env:ANDROID_SDK_ROOT }
if ($sdkRoot -and (Test-Path $sdkRoot)) {
    Write-Host "[已就绪] ANDROID_HOME -> $sdkRoot" -ForegroundColor Green
} else {
    Write-Host "[缺失]   ANDROID_HOME 未配置。" -ForegroundColor Yellow
    Write-Host "如需在本机直接编译 APK，请安装 Android Studio 或 Command-line Tools，然后执行："
    Write-Host '  sdkmanager "platforms;android-34" "build-tools;34.0.0" "ndk;26.3.11579264" "cmake;3.22.1"'
}

Write-Host ""
Write-Host "提示：若暂不安装本机 NDK/CMake，也可直接推送到 GitHub 仓库触发" -ForegroundColor Cyan
Write-Host "      .github/workflows/build-android-runtimes.yml 在云端交叉编译 .so 底座。" -ForegroundColor Cyan
