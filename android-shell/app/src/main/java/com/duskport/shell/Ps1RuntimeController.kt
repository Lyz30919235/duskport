package com.duskport.shell

import android.content.Context
import java.io.File
import java.util.concurrent.atomic.AtomicBoolean

/**
 * PS1 运行时生命周期控制器：负责加载核心/镜像、帧调度、音频驱动、记忆卡与即时存档。
 */
class Ps1RuntimeController(
    private val context: Context,
    private val surfaceView: Ps1SurfaceView,
    private val onStatus: (String) -> Unit,
    private val onFatalError: (String) -> Unit,
) {
    private val running = AtomicBoolean(false)
    private val paused = AtomicBoolean(false)
    private val audioPlayer = Ps1AudioPlayer()

    private var emuThread: Thread? = null
    private var gameCueFile: File? = null
    private var gameBinFile: File? = null
    private var deltaFile: File? = null
    private var srmFile: File? = null
    private var savesDir: File? = null
    private var currentMask = 0
    private var loaded = false
    @Volatile
    private var isJapanese = false

    fun isJapaneseMode(): Boolean = isJapanese

    fun hasJapaneseDelta(): Boolean = deltaFile?.isFile == true

    fun start(gameFile: File, initialJapanese: Boolean = false) {
        if (running.get()) return
        if (!Ps1LibretroBridge.isBridgeLoaded) {
            onFatalError("未加载 libduskport_libretro_bridge.so，请检查 arm64-v8a 原生库打包。")
            return
        }

        val coreFile = File(context.applicationInfo.nativeLibraryDir, "lib${BuildConfig.DUSK_NATIVE_LIB}.so")
        if (!coreFile.isFile) {
            onFatalError("未找到 PS1 核心库：${coreFile.name}")
            return
        }

        val sysDir = GameBootstrap.systemDirectory(context)
        val savDir = GameBootstrap.saveDirectory(context)
        savesDir = savDir
        val cardFile = File(savDir, "card1.srm")
        srmFile = cardFile
        gameCueFile = gameFile
        val binFile = File(gameFile.parentFile, "game.bin")
        val dpdFile = File(gameFile.parentFile, "jp_delta.dpd")
        gameBinFile = if (binFile.isFile) binFile else null
        deltaFile = if (dpdFile.isFile) dpdFile else null
        isJapanese = initialJapanese && hasJapaneseDelta()

        onStatus(if (isJapanese) "PS1 コアを起動中…" else "正在启动 PS1 核心…")
        Thread({
            val coreOk = Ps1LibretroBridge.nativeLoadCore(
                coreFile.absolutePath,
                sysDir.absolutePath,
                savDir.absolutePath,
            )
            if (!coreOk) {
                onFatalError("核心初始化失败：${Ps1LibretroBridge.nativeGetLastError()}")
                return@Thread
            }

            if (isJapanese && hasJapaneseDelta() && gameBinFile != null) {
                val okJp = Ps1LibretroBridge.nativeSetLanguageMode(
                    "jp",
                    deltaFile!!.absolutePath,
                    gameBinFile!!.absolutePath,
                )
                if (!okJp) {
                    isJapanese = false
                }
            } else {
                Ps1LibretroBridge.nativeSetLanguageMode(
                    "zh",
                    deltaFile?.absolutePath ?: "",
                    gameBinFile?.absolutePath ?: "",
                )
            }

            val gameOk = Ps1LibretroBridge.nativeLoadGame(
                gameFile.absolutePath,
                cardFile.absolutePath,
            )
            if (!gameOk) {
                val err = Ps1LibretroBridge.nativeGetLastError()
                Ps1LibretroBridge.nativeUnload(cardFile.absolutePath)
                onFatalError("镜像加载失败：$err")
                return@Thread
            }

            loaded = true
            val sampleRate = Ps1LibretroBridge.nativeGetSampleRate().takeIf { it > 0 } ?: 44100
            val fps = Ps1LibretroBridge.nativeGetTargetFps().takeIf { it in 20.0..120.0 } ?: 59.94
            val frameNs = (1_000_000_000.0 / fps).toLong()

            audioPlayer.start(sampleRate)
            running.set(true)
            paused.set(false)
            onStatus("")

            var nextTick = System.nanoTime()
            var lastFlushMs = System.currentTimeMillis()
            while (running.get()) {
                if (paused.get()) {
                    try {
                        Thread.sleep(20)
                    } catch (_: InterruptedException) {
                        break
                    }
                    nextTick = System.nanoTime()
                    continue
                }

                Ps1LibretroBridge.nativeRunFrame()
                surfaceView.requestRender()

                val nowMs = System.currentTimeMillis()
                if (nowMs - lastFlushMs >= 10_000L) {
                    Ps1LibretroBridge.nativeFlushSaveRam(cardFile.absolutePath)
                    lastFlushMs = nowMs
                }

                nextTick += frameNs
                val sleepNs = nextTick - System.nanoTime()
                if (sleepNs > 1_000_000L) {
                    try {
                        Thread.sleep(sleepNs / 1_000_000L, (sleepNs % 1_000_000L).toInt())
                    } catch (_: InterruptedException) {
                        break
                    }
                } else if (sleepNs < -frameNs * 4) {
                    nextTick = System.nanoTime()
                }
            }

            audioPlayer.stop()
            Ps1LibretroBridge.nativeUnload(cardFile.absolutePath)
            loaded = false
        }, "DuskPS1CoreLoop").also {
            emuThread = it
            it.isDaemon = true
            it.start()
        }
    }

    fun setInputMask(mask: Int) {
        currentMask = mask
        if (Ps1LibretroBridge.isBridgeLoaded) {
            Ps1LibretroBridge.nativeSetInputMask(mask)
        }
    }

    fun updateKeyBit(bit: Int, pressed: Boolean) {
        val next = if (pressed) currentMask or bit else currentMask and bit.inv()
        setInputMask(next)
    }

    fun pause() {
        paused.set(true)
        audioPlayer.pause()
        flushSaveRam()
    }

    fun resume() {
        if (running.get()) {
            paused.set(false)
            audioPlayer.resume()
        }
    }

    fun toggleMute(): Boolean {
        val next = !audioPlayer.isMuted()
        audioPlayer.setMuted(next)
        return next
    }

    fun isMuted(): Boolean = audioPlayer.isMuted()

    fun flushSaveRam(): Boolean {
        val path = srmFile?.absolutePath ?: return false
        return if (loaded && Ps1LibretroBridge.isBridgeLoaded) {
            Ps1LibretroBridge.nativeFlushSaveRam(path)
        } else {
            false
        }
    }

    private fun stateFile(slot: Int): File? {
        val dir = savesDir ?: return null
        val langTag = if (isJapanese) "jp" else "zh"
        return File(dir, "slot_${langTag}_${slot}.state")
    }

    fun getSlotExistsArray(): BooleanArray = BooleanArray(3) { idx ->
        stateFile(idx + 1)?.isFile == true
    }

    fun saveState(slot: Int): Boolean {
        val target = stateFile(slot) ?: return false
        if (!loaded || !Ps1LibretroBridge.isBridgeLoaded) return false
        return Ps1LibretroBridge.nativeSaveState(target.absolutePath)
    }

    fun loadState(slot: Int): Boolean {
        val target = stateFile(slot) ?: return false
        if (!loaded || !Ps1LibretroBridge.isBridgeLoaded) return false
        if (!target.isFile) return false
        return Ps1LibretroBridge.nativeLoadState(target.absolutePath)
    }

    fun switchLanguage(targetJapanese: Boolean, onDone: (Boolean, Boolean) -> Unit) {
        if (!loaded || !Ps1LibretroBridge.isBridgeLoaded) {
            onDone(false, isJapanese)
            return
        }
        val cue = gameCueFile ?: run {
            onDone(false, isJapanese)
            return
        }
        val card = srmFile ?: run {
            onDone(false, isJapanese)
            return
        }
        val wantJp = targetJapanese && hasJapaneseDelta() && gameBinFile != null
        val wasPaused = paused.get()
        paused.set(true)
        audioPlayer.pause()

        Thread({
            val lang = if (wantJp) "jp" else "zh"
            val modeOk = Ps1LibretroBridge.nativeSetLanguageMode(
                lang,
                deltaFile?.absolutePath ?: "",
                gameBinFile?.absolutePath ?: "",
            )
            val reloadOk = modeOk && Ps1LibretroBridge.nativeReloadGame(cue.absolutePath, card.absolutePath)
            if (reloadOk) {
                isJapanese = wantJp
            }
            if (!wasPaused) {
                paused.set(false)
                audioPlayer.resume()
            }
            onDone(reloadOk, isJapanese)
        }, "DuskPS1LangSwitch").start()
    }

    fun resetGame() {
        if (loaded && Ps1LibretroBridge.isBridgeLoaded) {
            Ps1LibretroBridge.nativeReset()
        }
    }

    fun stop() {
        running.set(false)
        paused.set(false)
        audioPlayer.stop()
        emuThread?.interrupt()
        try {
            emuThread?.join(1500)
        } catch (_: InterruptedException) {
        }
        emuThread = null
    }
}
