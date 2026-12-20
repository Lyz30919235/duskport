package com.duskport.shell

import android.content.Context
import java.io.File

/**
 * 引擎运行时桥接、assets 释放与私有存档目录隔离工具。
 */
object GameBootstrap {

    fun saveDirectory(context: Context): File {
        return File(context.getExternalFilesDir(null) ?: context.filesDir, "saves").apply {
            mkdirs()
        }
    }

    fun tryLoadRuntimeLibrary(libName: String): Boolean {
        return try {
            System.loadLibrary(libName)
            true
        } catch (_: UnsatisfiedLinkError) {
            false
        }
    }

    fun unpackAssetsIfNeeded(context: Context, assetDir: String, targetDir: File): Boolean {
        val marker = File(targetDir, ".duskport_ready")
        if (marker.exists()) return true
        return try {
            targetDir.mkdirs()
            copyAssetTree(context, assetDir, targetDir)
            marker.writeText("ok", Charsets.UTF_8)
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun copyAssetTree(context: Context, assetPath: String, destDir: File) {
        val entries = context.assets.list(assetPath) ?: return
        if (entries.isEmpty()) {
            destDir.parentFile?.mkdirs()
            context.assets.open(assetPath).use { ins ->
                destDir.outputStream().use { outs -> ins.copyTo(outs) }
            }
            return
        }
        destDir.mkdirs()
        for (entry in entries) {
            copyAssetTree(context, "$assetPath/$entry", File(destDir, entry))
        }
    }
}
