package com.duskport.shell

import android.content.Context
import android.os.StatFs
import java.io.File
import java.io.FileOutputStream

/**
 * 引擎运行时桥接、带空间检查与进度的 assets 释放，以及私有存档目录隔离工具。
 */
object GameBootstrap {

    private const val MIN_FREE_HEADROOM_BYTES = 64L * 1024L * 1024L
    private const val COPY_BUFFER_BYTES = 1024 * 1024
    private const val READY_MARKER = ".duskport_ready"

    private val PS1_EXT_PRIORITY = listOf(".cue", ".chd", ".pbp", ".iso", ".bin")

    fun saveDirectory(context: Context): File {
        return File(context.filesDir, "saves").apply { mkdirs() }
    }

    fun systemDirectory(context: Context): File {
        return File(context.filesDir, "system").apply { mkdirs() }
    }

    fun tryLoadRuntimeLibrary(libName: String): Boolean {
        return try {
            System.loadLibrary(libName)
            true
        } catch (_: UnsatisfiedLinkError) {
            false
        }
    }

    fun findPs1LaunchFile(gameDir: File): File? {
        if (!gameDir.isDirectory) return null
        val files = gameDir.walkTopDown().filter { it.isFile }.toList()
        for (ext in PS1_EXT_PRIORITY) {
            val match = files.firstOrNull { it.name.lowercase().endsWith(ext) }
            if (match != null) return match
        }
        return null
    }

    data class UnpackResult(
        val ok: Boolean,
        val totalBytes: Long = 0L,
        val errorMessage: String = "",
    )

    fun unpackAssetsIfNeeded(context: Context, assetDir: String, targetDir: File): Boolean {
        return unpackAssetsWithProgress(context, assetDir, targetDir, BuildConfig.VERSION_CODE) { _, _, _ -> }.ok
    }

    fun unpackAssetsWithProgress(
        context: Context,
        assetDir: String,
        targetDir: File,
        versionCode: Int,
        onProgress: (copiedBytes: Long, totalBytes: Long, currentName: String) -> Unit,
    ): UnpackResult {
        val assetFiles = collectAssetFiles(context, assetDir)
        if (assetFiles.isEmpty()) {
            return UnpackResult(false, 0L, "APK 内未找到 assets/$assetDir 游戏资源。")
        }

        val totalBytes = assetFiles.sumOf { it.second }
        val expectedMarker = "v=$versionCode;n=${assetFiles.size};b=$totalBytes"
        val marker = File(targetDir, READY_MARKER)
        if (marker.isFile && marker.readText(Charsets.UTF_8).trim() == expectedMarker) {
            val allPresent = assetFiles.all { (rel, size) ->
                val f = File(targetDir, rel)
                f.isFile && (size <= 0L || f.length() == size)
            }
            if (allPresent) {
                return UnpackResult(true, totalBytes)
            }
        }

        // 计算待写入空间需求并检查剩余存储空间
        targetDir.mkdirs()
        val existingBytes = assetFiles.sumOf { (rel, size) ->
            val f = File(targetDir, rel)
            if (f.isFile && size > 0L && f.length() == size) size else 0L
        }
        val needFree = (totalBytes - existingBytes).coerceAtLeast(0L) + MIN_FREE_HEADROOM_BYTES
        val available = try {
            StatFs(targetDir.absolutePath).availableBytes
        } catch (_: Exception) {
            Long.MAX_VALUE
        }
        if (available < needFree) {
            val needMb = needFree / (1024L * 1024L)
            val availMb = available / (1024L * 1024L)
            return UnpackResult(
                false,
                totalBytes,
                "设备剩余存储空间不足：需要约 ${needMb} MB，当前可用 ${availMb} MB。",
            )
        }

        return try {
            val buffer = ByteArray(COPY_BUFFER_BYTES)
            var copied = 0L
            for ((rel, size) in assetFiles) {
                val outFile = File(targetDir, rel)
                outFile.parentFile?.mkdirs()
                if (outFile.isFile && size > 0L && outFile.length() == size) {
                    copied += size
                    onProgress(copied, totalBytes, rel)
                    continue
                }
                val tmpFile = File(outFile.parentFile, "${outFile.name}.tmp")
                context.assets.open("$assetDir/$rel").use { ins ->
                    FileOutputStream(tmpFile).use { outs ->
                        while (true) {
                            val n = ins.read(buffer)
                            if (n <= 0) break
                            outs.write(buffer, 0, n)
                            copied += n
                            onProgress(copied, totalBytes, rel)
                        }
                        outs.flush()
                    }
                }
                if (outFile.exists()) outFile.delete()
                if (!tmpFile.renameTo(outFile)) {
                    tmpFile.copyTo(outFile, overwrite = true)
                    tmpFile.delete()
                }
            }
            marker.writeText(expectedMarker, Charsets.UTF_8)
            UnpackResult(true, totalBytes)
        } catch (e: Exception) {
            UnpackResult(false, totalBytes, "释放游戏资源失败：${e.message ?: e.javaClass.simpleName}")
        }
    }

    private fun collectAssetFiles(context: Context, assetRoot: String): List<Pair<String, Long>> {
        val result = mutableListOf<Pair<String, Long>>()
        fun walk(rel: String) {
            val fullPath = if (rel.isEmpty()) assetRoot else "$assetRoot/$rel"
            val entries = context.assets.list(fullPath) ?: return
            if (entries.isEmpty()) {
                val length = try {
                    context.assets.openFd(fullPath).use { it.length }
                } catch (_: Exception) {
                    -1L
                }
                result.add(rel to length)
                return
            }
            for (name in entries.sorted()) {
                val childRel = if (rel.isEmpty()) name else "$rel/$name"
                walk(childRel)
            }
        }
        walk("")
        return result
    }
}
