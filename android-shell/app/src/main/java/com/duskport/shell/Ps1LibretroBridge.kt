package com.duskport.shell

/**
 * 标准 libretro Joypad 位掩码常量（与 ps1_bridge/libretro.h 严格对齐）。
 */
object LibretroPad {
    const val B = 1 shl 0        // PS1 × (Cross)
    const val Y = 1 shl 1        // PS1 □ (Square)
    const val SELECT = 1 shl 2
    const val START = 1 shl 3
    const val UP = 1 shl 4
    const val DOWN = 1 shl 5
    const val LEFT = 1 shl 6
    const val RIGHT = 1 shl 7
    const val A = 1 shl 8        // PS1 ○ (Circle)
    const val X = 1 shl 9        // PS1 △ (Triangle)
    const val L1 = 1 shl 10
    const val R1 = 1 shl 11
    const val L2 = 1 shl 12
    const val R2 = 1 shl 13

    const val CROSS = B
    const val SQUARE = Y
    const val CIRCLE = A
    const val TRIANGLE = X
}

/**
 * DuskPort 自主可控 PS1 libretro 原生桥接封装。
 */
object Ps1LibretroBridge {
    val isBridgeLoaded: Boolean = try {
        System.loadLibrary("duskport_libretro_bridge")
        true
    } catch (_: UnsatisfiedLinkError) {
        false
    }

    external fun nativeLoadCore(coreSoPath: String, systemDir: String, saveDir: String): Boolean
    external fun nativeLoadGame(gamePath: String, srmPath: String): Boolean
    external fun nativeRunFrame()
    external fun nativeReset()
    external fun nativeUnload(srmPath: String)
    external fun nativeSetLanguageMode(lang: String, deltaPath: String, gameBinPath: String): Boolean
    external fun nativeIsJapaneseActive(): Boolean
    external fun nativeReloadGame(gamePath: String, srmPath: String): Boolean

    external fun nativeSetInputMask(mask: Int)
    external fun nativeDrainAudio(outBuffer: ShortArray, maxSamples: Int): Int
    external fun nativeGetSampleRate(): Int
    external fun nativeGetTargetFps(): Double
    external fun nativeGetLastError(): String

    external fun nativeFlushSaveRam(srmPath: String): Boolean
    external fun nativeSaveState(statePath: String): Boolean
    external fun nativeLoadState(statePath: String): Boolean

    external fun nativeGlInit()
    external fun nativeGlResize(width: Int, height: Int)
    external fun nativeGlRender()
    external fun nativeGlRelease()
}
