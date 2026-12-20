package com.duskport.shell

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.Gravity
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.documentfile.provider.DocumentFile
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

/**
 * DuskPort 双模式启动引导 Activity：
 * - standalone 模式：释放 assets/game 至私有目录并启动自编译原生运行时底座。
 * - external 模式：通过 Android SAF 选择外置数据包目录，校验 manifest.sha256.json 后挂载运行。
 */
class LauncherActivity : AppCompatActivity() {

    private lateinit var statusText: TextView

    private val pickDatapackLauncher = registerForActivityResult(
        ActivityResultContracts.OpenDocumentTree()
    ) { treeUri: Uri? ->
        if (treeUri != null) {
            contentResolver.takePersistableUriPermission(
                treeUri,
                Intent.FLAG_GRANT_READ_URI_PERMISSION
            )
            verifyAndMountExternalPack(treeUri)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = FrameLayout(this)
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(48, 48, 48, 48)
        }

        statusText = TextView(this).apply {
            text = "正在初始化 DuskPort (${BuildConfig.DUSK_ENGINE} / ${BuildConfig.DUSK_PACK_MODE})…"
            textSize = 16f
        }
        panel.addView(statusText)

        if (BuildConfig.DUSK_PACK_MODE == "external") {
            val pickBtn = Button(this).apply {
                text = getString(R.string.pick_datapack_btn)
                setOnClickListener { pickDatapackLauncher.launch(null) }
            }
            panel.addView(pickBtn)
            statusText.text = getString(R.string.pick_datapack_hint)
        } else {
            val gameDir = File(filesDir, "game")
            statusText.text = "正在准备内置游戏数据…"
            Thread {
                val ok = GameBootstrap.unpackAssetsIfNeeded(this, "game", gameDir)
                runOnUiThread {
                    if (ok) {
                        launchEngine(gameDir)
                    } else {
                        statusText.text = "内置游戏资源释放失败，请检查 standalone/assets/game。"
                    }
                }
            }.start()
        }

        root.addView(panel)
        root.addView(TouchOverlayView(this))
        setContentView(root)
    }

    private fun verifyAndMountExternalPack(treeUri: Uri) {
        val docRoot = DocumentFile.fromTreeUri(this, treeUri)
        val manifestDoc = docRoot?.findFile("manifest.sha256.json")
        if (manifestDoc == null) {
            Toast.makeText(this, "所选目录缺少 manifest.sha256.json", Toast.LENGTH_LONG).show()
            return
        }

        statusText.text = "正在校验外置数据包完整性…"
        Thread {
            val ok = try {
                val manifestText = contentResolver.openInputStream(manifestDoc.uri)
                    ?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
                val manifest = JSONObject(manifestText)
                val files = manifest.getJSONArray("files")
                var valid = true
                for (i in 0 until files.length()) {
                    val item = files.getJSONObject(i)
                    val relPath = item.getString("path")
                    val expectedHash = item.getString("sha256")
                    val targetDoc = resolveRelativeDoc(docRoot, relPath)
                    if (targetDoc == null || sha256(targetDoc.uri) != expectedHash) {
                        valid = false
                        break
                    }
                }
                valid
            } catch (_: Exception) {
                false
            }

            runOnUiThread {
                if (ok) {
                    statusText.text = "数据包校验通过，已就绪（请连接已编译的原生运行时 Activity）。"
                    GameBootstrap.tryLoadRuntimeLibrary(BuildConfig.DUSK_NATIVE_LIB)
                } else {
                    statusText.text = "数据包 SHA-256 校验失败，请重新同步完整文件。"
                }
            }
        }.start()
    }

    private fun resolveRelativeDoc(root: DocumentFile, relPath: String): DocumentFile? {
        var cur: DocumentFile? = root
        for (part in relPath.split("/")) {
            cur = cur?.findFile(part) ?: return null
        }
        return cur
    }

    private fun sha256(uri: Uri): String {
        val md = MessageDigest.getInstance("SHA-256")
        val buf = ByteArray(64 * 1024)
        contentResolver.openInputStream(uri)?.use { ins ->
            while (true) {
                val n = ins.read(buf)
                if (n <= 0) break
                md.update(buf, 0, n)
            }
        }
        return md.digest().joinToString("") { "%02x".format(it) }
    }

    private fun launchEngine(gameDir: File) {
        val loaded = GameBootstrap.tryLoadRuntimeLibrary(BuildConfig.DUSK_NATIVE_LIB)
        statusText.text = if (loaded) {
            "运行时 lib${BuildConfig.DUSK_NATIVE_LIB}.so 已加载，游戏目录：${gameDir.absolutePath}"
        } else {
            "游戏数据已就绪（${gameDir.absolutePath}）。尚未内置 lib${BuildConfig.DUSK_NATIVE_LIB}.so，请先执行云端/本地 NDK 编译底座。"
        }
    }
}
