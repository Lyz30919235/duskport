package com.duskport.shell

import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.Gravity
import android.view.KeyEvent
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.documentfile.provider.DocumentFile
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

/**
 * DuskPort 双模式启动与 PS1 原生运行 Activity：
 * - standalone 模式：首启带进度条释放 assets/game 至私有目录（二次启动秒开），
 *   PS1 引擎直接启动 GLSurfaceView + AudioTrack + 多点触控虚拟手柄 + 记忆卡/即时存档。
 * - external 模式：通过 Android SAF 选择外置数据包目录，校验 manifest.sha256.json 后挂载运行。
 */
class LauncherActivity : AppCompatActivity() {

    private lateinit var rootLayout: FrameLayout
    private lateinit var statusPanel: LinearLayout
    private lateinit var statusText: TextView
    private lateinit var progressBar: ProgressBar
    private lateinit var touchOverlay: TouchOverlayView
    private var settingsOverlay: OriginalSettingsOverlay? = null

    private var ps1SurfaceView: Ps1SurfaceView? = null
    private var ps1Controller: Ps1RuntimeController? = null
    private var opacityLevel = 1 // 0=低, 1=中, 2=高
    private var prefJapanese = false

    private val prefs by lazy { getSharedPreferences("duskport_prefs", MODE_PRIVATE) }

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
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        hideSystemBars()

        rootLayout = FrameLayout(this).apply {
            setBackgroundColor(Color.BLACK)
        }

        if (BuildConfig.DUSK_ENGINE == "ps1") {
            val surface = Ps1SurfaceView(this)
            ps1SurfaceView = surface
            rootLayout.addView(
                surface,
                FrameLayout.LayoutParams(
                    FrameLayout.LayoutParams.MATCH_PARENT,
                    FrameLayout.LayoutParams.MATCH_PARENT
                )
            )
        }

        statusPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.argb(220, 12, 12, 18))
            setPadding(64, 48, 64, 48)
        }

        val titleText = TextView(this).apply {
            text = getString(R.string.app_name)
            textSize = 22f
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            setPadding(0, 0, 0, 18)
        }
        statusPanel.addView(titleText)

        statusText = TextView(this).apply {
            text = "正在初始化 DuskPort (${BuildConfig.DUSK_ENGINE} / ${BuildConfig.DUSK_PACK_MODE})…"
            textSize = 15f
            setTextColor(Color.rgb(220, 224, 232))
            gravity = Gravity.CENTER
        }
        statusPanel.addView(statusText)

        progressBar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 1000
            progress = 0
            visibility = View.GONE
            val lp = LinearLayout.LayoutParams(
                (resources.displayMetrics.widthPixels * 0.55f).toInt().coerceAtLeast(360),
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = 24
            }
            layoutParams = lp
        }
        statusPanel.addView(progressBar)

        rootLayout.addView(
            statusPanel,
            FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT
            )
        )

        touchOverlay = TouchOverlayView(this).apply {
            visibility = if (BuildConfig.DUSK_ENGINE == "ps1") View.GONE else View.VISIBLE
            actionListener = object : TouchOverlayView.OverlayActionListener {
                override fun onInputMaskChanged(mask: Int) {
                    ps1Controller?.setInputMask(mask)
                }

                override fun onOpenMenu() {
                    showPs1Menu()
                }
            }
        }
        rootLayout.addView(
            touchOverlay,
            FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT
            )
        )

        setContentView(rootLayout)

        prefJapanese = prefs.getString("game_lang", "zh") == "jp"
        touchOverlay.updateLanguage(prefJapanese)

        if (BuildConfig.DUSK_ENGINE == "ps1") {
            val overlay = OriginalSettingsOverlay(this).apply {
                visibility = View.GONE
                listener = object : OriginalSettingsOverlay.Listener {
                    override fun onSwitchLanguage(targetJapanese: Boolean) {
                        val ctrl = ps1Controller ?: return
                        if (!ctrl.hasJapaneseDelta()) {
                            toast(if (ctrl.isJapaneseMode()) "日本語パッチが同梱されていません" else "未内置日文差分补丁")
                            return
                        }
                        if (targetJapanese == ctrl.isJapaneseMode()) return
                        ctrl.switchLanguage(targetJapanese) { ok, activeJp ->
                            runOnUiThread {
                                if (ok) {
                                    prefJapanese = activeJp
                                    prefs.edit().putString("game_lang", if (activeJp) "jp" else "zh").apply()
                                    touchOverlay.updateLanguage(activeJp)
                                    refreshSettingsOverlay()
                                    toast(if (activeJp) "日本語に切り替えました" else "已切换为简体中文")
                                } else {
                                    toast(if (ctrl.isJapaneseMode()) "言語切り替えに失敗しました" else "语言切换失败")
                                }
                            }
                        }
                    }

                    override fun onSaveState(slot: Int) {
                        val ctrl = ps1Controller ?: return
                        val ok = ctrl.saveState(slot)
                        val jp = ctrl.isJapaneseMode()
                        toast(
                            if (ok) {
                                if (jp) "スロット$slot にセーブしました" else "已保存即时存档槽 $slot"
                            } else {
                                if (jp) "セーブに失敗しました" else "即时存档失败"
                            }
                        )
                        refreshSettingsOverlay()
                    }

                    override fun onLoadState(slot: Int) {
                        val ctrl = ps1Controller ?: return
                        val ok = ctrl.loadState(slot)
                        val jp = ctrl.isJapaneseMode()
                        toast(
                            if (ok) {
                                if (jp) "スロット$slot をロードしました" else "已读取即时存档槽 $slot"
                            } else {
                                if (jp) "ロードできませんでした" else "槽 $slot 暂无存档或读取失败"
                            }
                        )
                        if (ok) settingsOverlay?.hide()
                    }

                    override fun onFlushMemoryCard() {
                        val ctrl = ps1Controller ?: return
                        val ok = ctrl.flushSaveRam()
                        val jp = ctrl.isJapaneseMode()
                        toast(
                            if (ok) {
                                if (jp) "メモリーカードに記録しました" else "记忆卡已保存"
                            } else {
                                if (jp) "記録データがありません" else "当前暂无可写入记忆卡数据"
                            }
                        )
                    }

                    override fun onCycleOpacity() {
                        opacityLevel = (opacityLevel + 1) % 3
                        val a = when (opacityLevel) {
                            0 -> 0.28f
                            1 -> 0.55f
                            else -> 0.85f
                        }
                        touchOverlay.setControlsOpacity(a)
                        refreshSettingsOverlay()
                    }

                    override fun onToggleControlsVisible() {
                        touchOverlay.setControlsVisible(!touchOverlay.isControlsVisible())
                        refreshSettingsOverlay()
                    }

                    override fun onToggleMute() {
                        val ctrl = ps1Controller ?: return
                        val muted = ctrl.toggleMute()
                        val jp = ctrl.isJapaneseMode()
                        toast(
                            if (muted) {
                                if (jp) "サウンド：オフ" else "已静音"
                            } else {
                                if (jp) "サウンド：オン" else "已恢复声音"
                            }
                        )
                        refreshSettingsOverlay()
                    }

                    override fun onResetGame() {
                        val ctrl = ps1Controller ?: return
                        ctrl.resetGame()
                        val jp = ctrl.isJapaneseMode()
                        settingsOverlay?.hide()
                        toast(if (jp) "タイトルに戻ります" else "已返回标题画面")
                    }

                    override fun onClose() {
                        settingsOverlay?.hide()
                    }
                }
            }
            settingsOverlay = overlay
            rootLayout.addView(
                overlay,
                FrameLayout.LayoutParams(
                    FrameLayout.LayoutParams.MATCH_PARENT,
                    FrameLayout.LayoutParams.MATCH_PARENT
                )
            )
        }

        if (BuildConfig.DUSK_PACK_MODE == "external") {
            val pickBtn = Button(this).apply {
                text = getString(R.string.pick_datapack_btn)
                setOnClickListener { pickDatapackLauncher.launch(null) }
            }
            statusPanel.addView(pickBtn)
            statusText.text = getString(R.string.pick_datapack_hint)
        } else {
            prepareStandaloneGame()
        }
    }

    private fun prepareStandaloneGame() {
        val gameDir = File(filesDir, "game")
        statusText.text = "正在检查内置游戏资源…"
        progressBar.visibility = View.VISIBLE
        progressBar.isIndeterminate = false

        Thread({
            var lastUiMs = 0L
            val result = GameBootstrap.unpackAssetsWithProgress(
                context = this,
                assetDir = "game",
                targetDir = gameDir,
                versionCode = BuildConfig.VERSION_CODE,
            ) { copied, total, name ->
                val now = System.currentTimeMillis()
                if (now - lastUiMs >= 80L || (total > 0 && copied >= total)) {
                    lastUiMs = now
                    runOnUiThread {
                        if (total > 0) {
                            val pct = ((copied * 1000L) / total).toInt().coerceIn(0, 1000)
                            val copiedMb = copied / (1024.0 * 1024.0)
                            val totalMb = total / (1024.0 * 1024.0)
                            progressBar.progress = pct
                            statusText.text = String.format(
                                "首次启动正在释放游戏镜像：%.1f / %.1f MB (%.0f%%)\n%s",
                                copiedMb, totalMb, pct / 10.0, name
                            )
                        } else {
                            statusText.text = "正在释放：$name"
                        }
                    }
                }
            }

            runOnUiThread {
                progressBar.visibility = View.GONE
                if (result.ok) {
                    launchEngine(gameDir)
                } else {
                    statusText.text = result.errorMessage.ifBlank {
                        "内置游戏资源释放失败，请检查 standalone/assets/game。"
                    }
                }
            }
        }, "DuskUnpackAssets").start()
    }

    private fun launchEngine(gameDir: File) {
        if (BuildConfig.DUSK_ENGINE == "ps1") {
            val launchFile = GameBootstrap.findPs1LaunchFile(gameDir)
            if (launchFile == null) {
                statusText.text = "未在 ${gameDir.absolutePath} 中找到 .cue/.bin 游戏镜像。"
                return
            }
            val surface = ps1SurfaceView ?: return
            val controller = Ps1RuntimeController(
                context = this,
                surfaceView = surface,
                onStatus = { msg ->
                    runOnUiThread {
                        if (msg.isEmpty()) {
                            statusPanel.visibility = View.GONE
                            touchOverlay.visibility = View.VISIBLE
                        } else {
                            statusPanel.visibility = View.VISIBLE
                            statusText.text = msg
                        }
                    }
                },
                onFatalError = { err ->
                    runOnUiThread {
                        statusPanel.visibility = View.VISIBLE
                        touchOverlay.visibility = View.GONE
                        statusText.text = err
                    }
                },
            )
            ps1Controller = controller
            controller.start(launchFile, initialJapanese = prefJapanese)
            return
        }

        val loaded = GameBootstrap.tryLoadRuntimeLibrary(BuildConfig.DUSK_NATIVE_LIB)
        statusText.text = if (loaded) {
            "运行时 lib${BuildConfig.DUSK_NATIVE_LIB}.so 已加载，游戏目录：${gameDir.absolutePath}"
        } else {
            "游戏数据已就绪（${gameDir.absolutePath}）。尚未内置 lib${BuildConfig.DUSK_NATIVE_LIB}.so，请先执行云端/本地 NDK 编译底座。"
        }
    }

    private fun currentSettingsSnapshot(): OriginalSettingsOverlay.Snapshot? {
        val ctrl = ps1Controller ?: return null
        return OriginalSettingsOverlay.Snapshot(
            isJapanese = ctrl.isJapaneseMode(),
            hasJpDelta = ctrl.hasJapaneseDelta(),
            opacityLevel = opacityLevel,
            controlsVisible = touchOverlay.isControlsVisible(),
            muted = ctrl.isMuted(),
            slotExists = ctrl.getSlotExistsArray(),
        )
    }

    private fun refreshSettingsOverlay() {
        val snap = currentSettingsSnapshot() ?: return
        settingsOverlay?.updateState(snap)
    }

    private fun showPs1Menu() {
        val snap = currentSettingsSnapshot() ?: return
        touchOverlay.updateLanguage(snap.isJapanese)
        settingsOverlay?.show(snap)
    }

    private fun verifyAndMountExternalPack(treeUri: Uri) {
        val docRoot = DocumentFile.fromTreeUri(this, treeUri)
        val manifestDoc = docRoot?.findFile("manifest.sha256.json")
        if (manifestDoc == null) {
            toast("所选目录缺少 manifest.sha256.json")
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
                    statusText.text = "数据包校验通过，已就绪。"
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

    private fun mapKeyEventToPadBit(keyCode: Int): Int = when (keyCode) {
        KeyEvent.KEYCODE_DPAD_UP -> LibretroPad.UP
        KeyEvent.KEYCODE_DPAD_DOWN -> LibretroPad.DOWN
        KeyEvent.KEYCODE_DPAD_LEFT -> LibretroPad.LEFT
        KeyEvent.KEYCODE_DPAD_RIGHT -> LibretroPad.RIGHT
        KeyEvent.KEYCODE_BUTTON_A, KeyEvent.KEYCODE_Z -> LibretroPad.CROSS
        KeyEvent.KEYCODE_BUTTON_B, KeyEvent.KEYCODE_X -> LibretroPad.CIRCLE
        KeyEvent.KEYCODE_BUTTON_X, KeyEvent.KEYCODE_A -> LibretroPad.SQUARE
        KeyEvent.KEYCODE_BUTTON_Y, KeyEvent.KEYCODE_S -> LibretroPad.TRIANGLE
        KeyEvent.KEYCODE_BUTTON_L1, KeyEvent.KEYCODE_Q -> LibretroPad.L1
        KeyEvent.KEYCODE_BUTTON_R1, KeyEvent.KEYCODE_W -> LibretroPad.R1
        KeyEvent.KEYCODE_BUTTON_START, KeyEvent.KEYCODE_ENTER -> LibretroPad.START
        KeyEvent.KEYCODE_BUTTON_SELECT, KeyEvent.KEYCODE_SPACE -> LibretroPad.SELECT
        else -> 0
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        val overlay = settingsOverlay
        if (overlay != null && overlay.isShowing()) {
            if (event.action == KeyEvent.ACTION_DOWN) {
                when (event.keyCode) {
                    KeyEvent.KEYCODE_DPAD_UP -> overlay.moveSelection(-1)
                    KeyEvent.KEYCODE_DPAD_DOWN -> overlay.moveSelection(1)
                    KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT -> {
                        if (event.repeatCount == 0) overlay.toggleCurrentSide()
                    }
                    KeyEvent.KEYCODE_BUTTON_B, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER, KeyEvent.KEYCODE_DPAD_CENTER -> {
                        if (event.repeatCount == 0) overlay.triggerSelected()
                    }
                    KeyEvent.KEYCODE_BUTTON_A, KeyEvent.KEYCODE_BACK, KeyEvent.KEYCODE_ESCAPE -> {
                        if (event.repeatCount == 0) overlay.hide()
                    }
                }
            }
            return true
        }
        return super.dispatchKeyEvent(event)
    }

    override fun onKeyDown(keyCode: Int, event: KeyEvent?): Boolean {
        val overlay = settingsOverlay
        if (overlay != null && overlay.isShowing()) {
            return true
        }
        val bit = mapKeyEventToPadBit(keyCode)
        if (bit != 0 && ps1Controller != null) {
            ps1Controller?.updateKeyBit(bit, true)
            return true
        }
        if (keyCode == KeyEvent.KEYCODE_BACK && ps1Controller != null) {
            showPs1Menu()
            return true
        }
        return super.onKeyDown(keyCode, event)
    }

    override fun onKeyUp(keyCode: Int, event: KeyEvent?): Boolean {
        val bit = mapKeyEventToPadBit(keyCode)
        if (bit != 0 && ps1Controller != null) {
            ps1Controller?.updateKeyBit(bit, false)
            return true
        }
        return super.onKeyUp(keyCode, event)
    }

    override fun onResume() {
        super.onResume()
        hideSystemBars()
        ps1SurfaceView?.onResume()
        ps1Controller?.resume()
    }

    override fun onPause() {
        ps1Controller?.pause()
        ps1SurfaceView?.onPause()
        super.onPause()
    }

    override fun onDestroy() {
        ps1Controller?.stop()
        ps1SurfaceView?.releaseGl()
        super.onDestroy()
    }

    private fun hideSystemBars() {
        WindowCompat.setDecorFitsSystemWindows(window, false)
        val controller = WindowCompat.getInsetsController(window, window.decorView)
        controller.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        controller.hide(WindowInsetsCompat.Type.systemBars())
    }

    private fun toast(msg: String) {
        Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()
    }
}
