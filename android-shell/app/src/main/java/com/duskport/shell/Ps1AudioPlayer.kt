package com.duskport.shell

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.Build
import java.util.concurrent.atomic.AtomicBoolean

/**
 * 低延迟立体声 PCM AudioTrack 播放线程（从 native 环形缓冲消费音频）。
 */
class Ps1AudioPlayer {

    private val running = AtomicBoolean(false)
    private val paused = AtomicBoolean(false)
    private val muted = AtomicBoolean(false)

    private var track: AudioTrack? = null
    private var worker: Thread? = null

    fun isMuted(): Boolean = muted.get()

    fun setMuted(value: Boolean) {
        muted.set(value)
        val t = track ?: return
        try {
            if (value) {
                t.setVolume(0f)
            } else {
                t.setVolume(1f)
            }
        } catch (_: Exception) {
        }
    }

    fun start(sampleRateHz: Int) {
        stop()
        val sr = sampleRateHz.coerceIn(11025, 96000)
        val channelMask = AudioFormat.CHANNEL_OUT_STEREO
        val encoding = AudioFormat.ENCODING_PCM_16BIT
        val minBufBytes = AudioTrack.getMinBufferSize(sr, channelMask, encoding)
            .coerceAtLeast(4096)
        val bufBytes = (minBufBytes * 2).coerceAtLeast(8192)

        val builder = AudioTrack.Builder()
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_GAME)
                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                    .build()
            )
            .setAudioFormat(
                AudioFormat.Builder()
                    .setEncoding(encoding)
                    .setSampleRate(sr)
                    .setChannelMask(channelMask)
                    .build()
            )
            .setBufferSizeInBytes(bufBytes)
            .setTransferMode(AudioTrack.MODE_STREAM)

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            builder.setPerformanceMode(AudioTrack.PERFORMANCE_MODE_LOW_LATENCY)
        }

        val audioTrack = try {
            builder.build()
        } catch (_: Exception) {
            return
        }

        if (audioTrack.state != AudioTrack.STATE_INITIALIZED) {
            audioTrack.release()
            return
        }

        track = audioTrack
        audioTrack.setVolume(if (muted.get()) 0f else 1f)
        running.set(true)
        paused.set(false)
        audioTrack.play()

        worker = Thread({
            val pcm = ShortArray(2048)
            while (running.get()) {
                if (paused.get()) {
                    try {
                        Thread.sleep(15)
                    } catch (_: InterruptedException) {
                        break
                    }
                    continue
                }
                val read = Ps1LibretroBridge.nativeDrainAudio(pcm, pcm.size)
                if (read > 0) {
                    if (!muted.get()) {
                        audioTrack.write(pcm, 0, read)
                    }
                } else {
                    try {
                        Thread.sleep(4)
                    } catch (_: InterruptedException) {
                        break
                    }
                }
            }
        }, "DuskPS1Audio").apply {
            isDaemon = true
            start()
        }
    }

    fun pause() {
        paused.set(true)
        try {
            track?.pause()
            track?.flush()
        } catch (_: Exception) {
        }
    }

    fun resume() {
        paused.set(false)
        try {
            track?.play()
        } catch (_: Exception) {
        }
    }

    fun stop() {
        running.set(false)
        paused.set(false)
        worker?.interrupt()
        try {
            worker?.join(500)
        } catch (_: InterruptedException) {
        }
        worker = null
        try {
            track?.pause()
            track?.flush()
            track?.stop()
            track?.release()
        } catch (_: Exception) {
        }
        track = null
    }
}
