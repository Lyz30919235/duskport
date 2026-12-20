package com.duskport.shell

import android.content.Context
import android.graphics.Color
import android.view.Gravity
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout

/**
 * 折叠式移动端触屏辅助栏（右键菜单、快进、隐藏文本框）。
 */
class TouchOverlayView(context: Context) : FrameLayout(context) {

    interface OverlayActionListener {
        fun onRightClickMenu() {}
        fun onToggleSkip() {}
        fun onHideWindow() {}
        fun onPs1Button(keyCodeName: String) {}
        fun onQuickSave() {}
    }

    var actionListener: OverlayActionListener? = null
    private var expanded = false

    init {
        val container = LinearLayout(context).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.END or Gravity.BOTTOM
            setBackgroundColor(Color.argb(110, 20, 20, 28))
            setPadding(12, 8, 12, 8)
        }

        val actionButtons = mutableListOf<Button>()
        if (BuildConfig.DUSK_ENGINE == "ps1") {
            val saveBtn = Button(context).apply {
                text = "即时存档"
                visibility = GONE
                setOnClickListener { actionListener?.onQuickSave() }
            }
            val startBtn = Button(context).apply {
                text = "Start"
                visibility = GONE
                setOnClickListener { actionListener?.onPs1Button("START") }
            }
            val circleBtn = Button(context).apply {
                text = "○"
                visibility = GONE
                setOnClickListener { actionListener?.onPs1Button("CIRCLE") }
            }
            val crossBtn = Button(context).apply {
                text = "×"
                visibility = GONE
                setOnClickListener { actionListener?.onPs1Button("CROSS") }
            }
            val padLayout = LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.START or Gravity.BOTTOM
                setBackgroundColor(Color.argb(95, 20, 20, 28))
                setPadding(10, 8, 10, 8)
            }
            listOf("←" to "LEFT", "↑" to "UP", "↓" to "DOWN", "→" to "RIGHT").forEach { (label, code) ->
                val dpadBtn = Button(context).apply {
                    text = label
                    visibility = GONE
                    setOnClickListener { actionListener?.onPs1Button(code) }
                }
                actionButtons.add(dpadBtn)
                padLayout.addView(dpadBtn)
            }
            addView(
                padLayout,
                LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply {
                    gravity = Gravity.BOTTOM or Gravity.START
                    setMargins(16, 16, 16, 16)
                }
            )
            actionButtons.addAll(listOf(saveBtn, startBtn, crossBtn, circleBtn))
            listOf(saveBtn, startBtn, crossBtn, circleBtn).forEach { container.addView(it) }
        } else {
            val menuBtn = Button(context).apply {
                text = "菜单"
                visibility = GONE
                setOnClickListener { actionListener?.onRightClickMenu() }
            }
            val skipBtn = Button(context).apply {
                text = "快进"
                visibility = GONE
                setOnClickListener { actionListener?.onToggleSkip() }
            }
            val hideBtn = Button(context).apply {
                text = "隐框"
                visibility = GONE
                setOnClickListener { actionListener?.onHideWindow() }
            }
            actionButtons.addAll(listOf(menuBtn, skipBtn, hideBtn))
            listOf(menuBtn, skipBtn, hideBtn).forEach { container.addView(it) }
        }

        val toggleBtn = Button(context).apply {
            text = "工具"
            setOnClickListener {
                expanded = !expanded
                val v = if (expanded) VISIBLE else GONE
                actionButtons.forEach { it.visibility = v }
            }
        }
        container.addView(toggleBtn)

        val lp = LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply {
            gravity = Gravity.BOTTOM or Gravity.END
            setMargins(16, 16, 16, 16)
        }
        addView(container, lp)
    }
}
