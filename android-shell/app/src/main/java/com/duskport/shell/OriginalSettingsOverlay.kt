package com.duskport.shell

import android.content.Context
import android.graphics.Color
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/**
 * 1:1 复刻原作风格的设置叠加界面：
 * - twilight_human（《探索篇》/《究明篇》）：复刻 MENUDAT.BIN 深墨黑底 + 双细框明朝体 + 选中行纯白底深青字高亮条；
 * - twilight_spike（《再会篇》）：复刻 TWILIGHT/t1064 深蓝暗夜渐变底 + 银蓝细框 + 发光银边选中高亮条。
 *
 * 所有文字与右上角按钮均随当前中/日语言实时切换，同时支持触屏点击与按键/手柄导航。
 */
class OriginalSettingsOverlay(context: Context) : FrameLayout(context) {

    data class Snapshot(
        val isJapanese: Boolean,
        val hasJpDelta: Boolean,
        val opacityLevel: Int, // 0=低/薄, 1=中, 2=高/濃
        val controlsVisible: Boolean,
        val muted: Boolean,
        val slotExists: BooleanArray, // length 3
    )

    interface Listener {
        fun onSwitchLanguage(targetJapanese: Boolean)
        fun onSaveState(slot: Int)
        fun onLoadState(slot: Int)
        fun onFlushMemoryCard()
        fun onCycleOpacity()
        fun onToggleControlsVisible()
        fun onToggleMute()
        fun onResetGame()
        fun onClose()
    }

    private val isSpike = BuildConfig.DUSK_UI_THEME == "twilight_spike"
    private var snapshot = Snapshot(
        isJapanese = false,
        hasJpDelta = false,
        opacityLevel = 1,
        controlsVisible = true,
        muted = false,
        slotExists = booleanArrayOf(false, false, false),
    )

    var listener: Listener? = null

    private val windowBox: LinearLayout
    private val titleView: TextView
    private val scrollView: ScrollView
    private val listContainer: LinearLayout
    private val footerView: LinearLayout
    private val confirmHint: TextView
    private val backHint: TextView

    private data class MenuItem(
        val label: String,
        val value: String,
        val enabled: Boolean = true,
        val action: () -> Unit,
    )

    private var menuItems: List<MenuItem> = emptyList()
    private val rowViews = mutableListOf<LinearLayout>()
    private var selectedIndex = 0

    init {
        setBackgroundColor(Color.argb(175, 0, 0, 0))
        isClickable = true
        isFocusable = false
        isFocusableInTouchMode = false
        descendantFocusability = FOCUS_BLOCK_DESCENDANTS
        setOnClickListener { listener?.onClose() }

        val frameBg = if (isSpike) {
            GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                intArrayOf(Color.argb(236, 9, 16, 38), Color.argb(242, 4, 7, 20))
            ).apply {
                cornerRadius = dp(6).toFloat()
                setStroke(dp(1), Color.argb(210, 140, 168, 224))
            }
        } else {
            GradientDrawable().apply {
                setColor(Color.argb(238, 6, 8, 14))
                cornerRadius = 0f
                setStroke(dp(2), Color.argb(235, 228, 236, 245))
            }
        }

        val innerBorder = if (isSpike) null else LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            background = GradientDrawable().apply {
                setColor(Color.TRANSPARENT)
                setStroke(dp(1), Color.argb(160, 108, 165, 205))
            }
            setPadding(dp(20), dp(14), dp(20), dp(12))
        }

        windowBox = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            background = frameBg
            isClickable = true
            isFocusable = false
            isFocusableInTouchMode = false
            setPadding(dp(if (isSpike) 22 else 4), dp(if (isSpike) 16 else 4), dp(if (isSpike) 22 else 4), dp(if (isSpike) 14 else 4))
        }

        val contentRoot = innerBorder ?: windowBox
        if (innerBorder != null) {
            windowBox.addView(
                innerBorder,
                LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                )
            )
        }

        titleView = TextView(context).apply {
            typeface = Typeface.SERIF
            setTextSize(TypedValue.COMPLEX_UNIT_SP, if (isSpike) 18f else 19f)
            setTextColor(if (isSpike) Color.rgb(228, 235, 250) else Color.rgb(245, 248, 252))
            gravity = Gravity.CENTER
            setShadowLayer(2f, 1.5f, 1.5f, Color.BLACK)
            setPadding(0, dp(2), 0, dp(8))
        }
        contentRoot.addView(titleView)

        val divider = View(context).apply {
            setBackgroundColor(if (isSpike) Color.argb(150, 118, 148, 208) else Color.argb(180, 190, 208, 224))
        }
        contentRoot.addView(
            divider,
            LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(1)).apply {
                bottomMargin = dp(8)
            }
        )

        scrollView = ScrollView(context).apply {
            isVerticalScrollBarEnabled = false
            isFocusable = false
            isFocusableInTouchMode = false
        }
        listContainer = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
        }
        scrollView.addView(
            listContainer,
            LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT)
        )
        contentRoot.addView(
            scrollView,
            LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f)
        )

        val dividerBottom = View(context).apply {
            setBackgroundColor(if (isSpike) Color.argb(120, 118, 148, 208) else Color.argb(140, 190, 208, 224))
        }
        contentRoot.addView(
            dividerBottom,
            LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(1)).apply {
                topMargin = dp(8)
                bottomMargin = dp(6)
            }
        )

        footerView = LinearLayout(context).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }
        confirmHint = TextView(context).apply {
            typeface = Typeface.SERIF
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            setTextColor(Color.rgb(225, 232, 240))
            setShadowLayer(1.5f, 1f, 1f, Color.BLACK)
            setPadding(0, 0, dp(22), 0)
        }
        backHint = TextView(context).apply {
            typeface = Typeface.SERIF
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            setTextColor(Color.rgb(225, 232, 240))
            setShadowLayer(1.5f, 1f, 1f, Color.BLACK)
        }
        footerView.addView(makeBadge("○", Color.rgb(232, 92, 96)))
        footerView.addView(confirmHint)
        footerView.addView(makeBadge("×", Color.rgb(98, 158, 242)))
        footerView.addView(backHint)
        contentRoot.addView(footerView)

        val screenW = context.resources.displayMetrics.widthPixels
        val screenH = context.resources.displayMetrics.heightPixels
        val boxW = (screenW * 0.60f).toInt().coerceIn(dp(360), dp(620))
        val boxH = (screenH * 0.84f).toInt().coerceIn(dp(260), dp(460))
        addView(
            windowBox,
            LayoutParams(boxW, boxH).apply {
                gravity = Gravity.CENTER
            }
        )
    }

    private fun makeBadge(symbol: String, color: Int): TextView = TextView(context).apply {
        text = symbol
        typeface = Typeface.DEFAULT_BOLD
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
        setTextColor(Color.WHITE)
        gravity = Gravity.CENTER
        background = GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setColor(Color.argb(220, Color.red(color), Color.green(color), Color.blue(color)))
        }
        val sz = dp(18)
        layoutParams = LinearLayout.LayoutParams(sz, sz).apply { rightMargin = dp(5) }
    }

    fun show(state: Snapshot) {
        snapshot = state
        visibility = VISIBLE
        selectedIndex = 0
        rebuild()
    }

    fun updateState(state: Snapshot) {
        snapshot = state
        if (visibility == VISIBLE) {
            rebuild()
        }
    }

    fun hide() {
        visibility = GONE
    }

    fun isShowing(): Boolean = visibility == VISIBLE

    fun moveSelection(delta: Int) {
        if (menuItems.isEmpty()) return
        val n = menuItems.size
        selectedIndex = ((selectedIndex + delta) % n + n) % n
        refreshHighlight()
    }

    fun triggerSelected() {
        val item = menuItems.getOrNull(selectedIndex) ?: return
        if (item.enabled) item.action()
    }

    fun toggleCurrentSide() {
        if (selectedIndex == 0 && snapshot.hasJpDelta) {
            listener?.onSwitchLanguage(!snapshot.isJapanese)
        } else {
            triggerSelected()
        }
    }

    private fun rebuild() {
        val jp = snapshot.isJapanese
        titleView.text = if (isSpike) {
            if (jp) "設　定" else "设　定"
        } else {
            if (jp) "準備　―　設定" else "准备　―　设定"
        }
        confirmHint.text = if (jp) "決定" else "确定"
        backHint.text = if (jp) "戻る" else "返回"

        val opacityStr = when (snapshot.opacityLevel) {
            0 -> if (jp) "薄" else "低"
            1 -> if (jp) "中" else "中"
            else -> if (jp) "濃" else "高"
        }
        val visStr = if (snapshot.controlsVisible) {
            if (jp) "表示" else "显示"
        } else {
            if (jp) "非表示" else "隐藏"
        }
        val soundStr = if (snapshot.muted) {
            if (jp) "オフ" else "静音"
        } else {
            if (jp) "オン" else "开启"
        }
        val langVal = if (!snapshot.hasJpDelta) {
            if (jp) "未同梱" else "未内置日文补丁"
        } else if (jp) {
            "◀ 日本語 ▶"
        } else {
            "◀ 简体中文 ▶"
        }

        val items = mutableListOf<MenuItem>()
        items += MenuItem(
            label = if (jp) "言語設定" else "语言设置",
            value = langVal,
            enabled = snapshot.hasJpDelta,
        ) {
            listener?.onSwitchLanguage(!snapshot.isJapanese)
        }

        for (slot in 1..3) {
            val exists = snapshot.slotExists.getOrNull(slot - 1) == true
            items += MenuItem(
                label = if (jp) {
                    if (isSpike) "セーブ　スロット$slot" else "途中セーブ　$slot"
                } else {
                    "即时存档　槽位$slot"
                },
                value = if (exists) {
                    if (jp) "記録あり" else "已有存档"
                } else {
                    if (jp) "空き" else "空"
                },
            ) { listener?.onSaveState(slot) }
        }

        for (slot in 1..3) {
            val exists = snapshot.slotExists.getOrNull(slot - 1) == true
            items += MenuItem(
                label = if (jp) {
                    if (isSpike) "ロード　スロット$slot" else "途中ロード　$slot"
                } else {
                    "即时读档　槽位$slot"
                },
                value = if (exists) {
                    if (jp) "読込可" else "可读取"
                } else {
                    if (jp) "―" else "―"
                },
                enabled = exists,
            ) { listener?.onLoadState(slot) }
        }

        items += MenuItem(
            label = if (jp) "メモリーカード記録" else "写入记忆卡存档",
            value = ".srm",
        ) { listener?.onFlushMemoryCard() }

        items += MenuItem(
            label = if (jp) "パッド透過度" else "手柄透明度",
            value = opacityStr,
        ) { listener?.onCycleOpacity() }

        items += MenuItem(
            label = if (jp) "仮想パッド表示" else "虚拟手柄显隐",
            value = visStr,
        ) { listener?.onToggleControlsVisible() }

        items += MenuItem(
            label = if (jp) "サウンド出力" else "声音输出",
            value = soundStr,
        ) { listener?.onToggleMute() }

        items += MenuItem(
            label = if (jp) {
                if (isSpike) "タイトルへ戻る" else "タイトルに戻る"
            } else {
                "返回标题画面"
            },
            value = "",
        ) { listener?.onResetGame() }

        items += MenuItem(
            label = if (jp) "戻る" else "返回游戏",
            value = "",
        ) { listener?.onClose() }

        menuItems = items
        if (selectedIndex >= items.size) selectedIndex = items.size - 1

        listContainer.removeAllViews()
        rowViews.clear()
        items.forEachIndexed { idx, item ->
            val row = LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(14), dp(7), dp(14), dp(7))
                isClickable = true
                setOnClickListener {
                    selectedIndex = idx
                    refreshHighlight()
                    if (item.enabled) item.action()
                }
            }
            val labelTv = TextView(context).apply {
                text = item.label
                typeface = Typeface.SERIF
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
                layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
            }
            val valTv = TextView(context).apply {
                text = item.value
                typeface = Typeface.SERIF
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
                gravity = Gravity.END
            }
            row.addView(labelTv)
            row.addView(valTv)
            listContainer.addView(
                row,
                LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply { bottomMargin = dp(2) }
            )
            rowViews.add(row)
        }
        refreshHighlight()
    }

    private fun refreshHighlight() {
        rowViews.forEachIndexed { idx, row ->
            val item = menuItems[idx]
            val selected = idx == selectedIndex
            val labelTv = row.getChildAt(0) as TextView
            val valTv = row.getChildAt(1) as TextView

            if (isSpike) {
                if (selected) {
                    row.background = GradientDrawable().apply {
                        setColor(Color.argb(215, 32, 58, 118))
                        cornerRadius = dp(3).toFloat()
                        setStroke(dp(1), Color.argb(240, 198, 218, 255))
                    }
                    labelTv.setTextColor(Color.WHITE)
                    valTv.setTextColor(Color.rgb(212, 232, 255))
                    labelTv.setShadowLayer(2f, 1f, 1f, Color.rgb(10, 20, 48))
                    valTv.setShadowLayer(2f, 1f, 1f, Color.rgb(10, 20, 48))
                } else {
                    row.background = null
                    val c = if (item.enabled) Color.rgb(206, 216, 236) else Color.argb(110, 160, 170, 190)
                    labelTv.setTextColor(c)
                    valTv.setTextColor(if (item.enabled) Color.rgb(142, 182, 232) else Color.argb(100, 140, 150, 170))
                    labelTv.setShadowLayer(1.5f, 1f, 1f, Color.BLACK)
                    valTv.setShadowLayer(1.5f, 1f, 1f, Color.BLACK)
                }
            } else {
                // 1:1 复刻 MENUDAT #1：纯白高亮底条 + 深青蓝明朝体字样
                if (selected) {
                    row.background = GradientDrawable().apply {
                        setColor(Color.argb(250, 245, 248, 252))
                        cornerRadius = 0f
                    }
                    labelTv.setTextColor(Color.rgb(16, 78, 138))
                    valTv.setTextColor(Color.rgb(20, 96, 156))
                    labelTv.setShadowLayer(0f, 0f, 0f, Color.TRANSPARENT)
                    valTv.setShadowLayer(0f, 0f, 0f, Color.TRANSPARENT)
                } else {
                    row.background = null
                    val c = if (item.enabled) Color.rgb(236, 242, 248) else Color.argb(110, 180, 190, 200)
                    labelTv.setTextColor(c)
                    valTv.setTextColor(if (item.enabled) Color.rgb(112, 206, 236) else Color.argb(100, 140, 160, 170))
                    labelTv.setShadowLayer(1.5f, 1.2f, 1.2f, Color.BLACK)
                    valTv.setShadowLayer(1.5f, 1.2f, 1.2f, Color.BLACK)
                }
            }
        }
        rowViews.getOrNull(selectedIndex)?.let { selectedRow ->
            scrollView.post {
                scrollView.requestChildRectangleOnScreen(
                    selectedRow,
                    Rect(0, 0, selectedRow.width, selectedRow.height),
                    true
                )
            }
        }
    }

    private fun dp(v: Int): Int = (v * context.resources.displayMetrics.density).toInt()
}
