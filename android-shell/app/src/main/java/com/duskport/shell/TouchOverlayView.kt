package com.duskport.shell

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout

/**
 * 移动端触控辅助层：
 * - PS1 模式：多点触控虚拟手柄画布（十字键、○/×/△/□、L1/R1、START/SELECT），
 *   实时输出 libretro 位掩码；右上角“菜单”触发存档/读档/透明度/显隐/静音/重启面板。
 * - 其他引擎：保留折叠式快捷工具栏。
 */
class TouchOverlayView(context: Context) : FrameLayout(context) {

    interface OverlayActionListener {
        fun onRightClickMenu() {}
        fun onToggleSkip() {}
        fun onHideWindow() {}
        fun onPs1Button(keyCodeName: String) {}
        fun onQuickSave() {}
        fun onInputMaskChanged(mask: Int) {}
        fun onOpenMenu() {}
    }

    var actionListener: OverlayActionListener? = null
    private var expanded = false
    private var padView: Ps1GamepadCanvas? = null
    private var ps1MenuBtn: Button? = null
    private val isSpike = BuildConfig.DUSK_UI_THEME == "twilight_spike"

    init {
        if (BuildConfig.DUSK_ENGINE == "ps1") {
            val gamepad = Ps1GamepadCanvas(context) { mask ->
                actionListener?.onInputMaskChanged(mask)
            }
            padView = gamepad
            addView(
                gamepad,
                LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT)
            )

            val menuBtn = Button(context).apply {
                text = "设定"
                typeface = Typeface.SERIF
                textSize = 13f
                alpha = 0.85f
                isAllCaps = false
                setTextColor(if (isSpike) Color.rgb(228, 236, 252) else Color.rgb(245, 248, 252))
                setShadowLayer(1.5f, 1f, 1f, Color.BLACK)
                background = GradientDrawable().apply {
                    if (isSpike) {
                        setColor(Color.argb(185, 10, 18, 42))
                        cornerRadius = 8f
                        setStroke(2, Color.argb(200, 142, 170, 224))
                    } else {
                        setColor(Color.argb(190, 8, 10, 16))
                        cornerRadius = 0f
                        setStroke(2, Color.argb(215, 226, 235, 245))
                    }
                }
                setPadding(28, 8, 28, 8)
                minHeight = 0
                minimumHeight = 0
                isFocusable = false
                isFocusableInTouchMode = false
                setOnClickListener { actionListener?.onOpenMenu() }
            }
            ps1MenuBtn = menuBtn
            addView(
                menuBtn,
                LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply {
                    gravity = Gravity.TOP or Gravity.END
                    setMargins(16, 16, 16, 16)
                }
            )
        } else {
            val container = LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.END or Gravity.BOTTOM
                setBackgroundColor(Color.argb(110, 20, 20, 28))
                setPadding(12, 8, 12, 8)
            }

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
            val actionButtons = listOf(menuBtn, skipBtn, hideBtn)
            actionButtons.forEach { container.addView(it) }

            val toggleBtn = Button(context).apply {
                text = "工具"
                setOnClickListener {
                    expanded = !expanded
                    val v = if (expanded) VISIBLE else GONE
                    actionButtons.forEach { it.visibility = v }
                }
            }
            container.addView(toggleBtn)

            addView(
                container,
                LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply {
                    gravity = Gravity.BOTTOM or Gravity.END
                    setMargins(16, 16, 16, 16)
                }
            )
        }
    }

    fun setControlsOpacity(alpha: Float) {
        padView?.setOverlayAlpha(alpha)
    }

    fun setControlsVisible(visible: Boolean) {
        padView?.setControlsVisible(visible)
    }

    fun isControlsVisible(): Boolean = padView?.controlsVisible ?: true

    fun updateLanguage(isJapanese: Boolean) {
        ps1MenuBtn?.text = if (isJapanese) {
            if (isSpike) "設定" else "準備"
        } else {
            if (isSpike) "设定" else "准备"
        }
    }

    private class Ps1GamepadCanvas(
        context: Context,
        private val onMaskChanged: (Int) -> Unit,
    ) : View(context) {

        private data class CircleBtn(
            val label: String,
            val bit: Int,
            var cx: Float = 0f,
            var cy: Float = 0f,
            var r: Float = 0f,
            val accent: Int,
        )

        private data class PillBtn(
            val label: String,
            val bit: Int,
            val rect: RectF = RectF(),
        )

        private val dpadCenter = floatArrayOf(0f, 0f)
        private var dpadRadius = 0f

        private val faceButtons = listOf(
            CircleBtn("△", LibretroPad.TRIANGLE, accent = Color.rgb(64, 210, 160)),
            CircleBtn("○", LibretroPad.CIRCLE, accent = Color.rgb(240, 100, 100)),
            CircleBtn("×", LibretroPad.CROSS, accent = Color.rgb(100, 165, 255)),
            CircleBtn("□", LibretroPad.SQUARE, accent = Color.rgb(235, 130, 210)),
        )

        private val shoulderButtons = listOf(
            PillBtn("L1", LibretroPad.L1),
            PillBtn("R1", LibretroPad.R1),
            PillBtn("SELECT", LibretroPad.SELECT),
            PillBtn("START", LibretroPad.START),
        )

        private val fillPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
        private val strokePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            style = Paint.Style.STROKE
            strokeWidth = 3f
        }
        private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.WHITE
            textAlign = Paint.Align.CENTER
        }
        private val dpadPath = Path()

        private var overlayAlpha = 0.55f
        var controlsVisible = true
            private set

        private val pointerMasks = HashMap<Int, Int>()
        private var activeMask = 0

        fun setOverlayAlpha(alpha: Float) {
            overlayAlpha = alpha.coerceIn(0.15f, 0.95f)
            invalidate()
        }

        fun setControlsVisible(visible: Boolean) {
            controlsVisible = visible
            if (!visible) {
                pointerMasks.clear()
                emitMask(0)
            }
            invalidate()
        }

        override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
            super.onSizeChanged(w, h, oldw, oldh)
            val minDim = w.coerceAtMost(h).toFloat()

            dpadRadius = minDim * 0.21f
            dpadCenter[0] = dpadRadius * 1.15f + 24f
            dpadCenter[1] = h - dpadRadius * 1.15f - 20f

            val clusterR = minDim * 0.145f
            val btnR = minDim * 0.085f
            val fcx = w - dpadRadius * 1.15f - 24f
            val fcy = h - dpadRadius * 1.15f - 20f
            // 上=△, 右=○, 下=×, 左=□
            faceButtons[0].apply { cx = fcx; cy = fcy - clusterR; r = btnR }
            faceButtons[1].apply { cx = fcx + clusterR; cy = fcy; r = btnR }
            faceButtons[2].apply { cx = fcx; cy = fcy + clusterR; r = btnR }
            faceButtons[3].apply { cx = fcx - clusterR; cy = fcy; r = btnR }

            val shW = minDim * 0.20f
            val shH = minDim * 0.095f
            shoulderButtons[0].rect.set(28f, 24f, 28f + shW, 24f + shH) // L1
            shoulderButtons[1].rect.set(w - 28f - shW - 140f, 24f, w - 28f - 140f, 24f + shH) // R1 (避开右上菜单按钮)

            val ssW = minDim * 0.18f
            val ssH = minDim * 0.078f
            val ssY = h - ssH - 24f
            shoulderButtons[2].rect.set(w * 0.5f - ssW - 18f, ssY, w * 0.5f - 18f, ssY + ssH) // SELECT
            shoulderButtons[3].rect.set(w * 0.5f + 18f, ssY, w * 0.5f + ssW + 18f, ssY + ssH) // START

            textPaint.textSize = btnR * 0.85f
        }

        override fun onDraw(canvas: Canvas) {
            if (!controlsVisible) return
            val baseA = (overlayAlpha * 170).toInt().coerceIn(20, 220)
            val pressedA = (overlayAlpha * 235 + 30).toInt().coerceIn(80, 255)
            val strokeA = (overlayAlpha * 220).toInt().coerceIn(40, 240)

            // 十字键底盘
            fillPaint.color = Color.argb((baseA * 0.55f).toInt(), 20, 24, 34)
            strokePaint.color = Color.argb(strokeA, 220, 228, 240)
            canvas.drawCircle(dpadCenter[0], dpadCenter[1], dpadRadius * 1.05f, fillPaint)
            canvas.drawCircle(dpadCenter[0], dpadCenter[1], dpadRadius * 1.05f, strokePaint)

            val arm = dpadRadius * 0.34f
            val len = dpadRadius * 0.92f
            drawDpadArm(canvas, dpadCenter[0], dpadCenter[1], -arm, -len, arm, 0f, LibretroPad.UP, baseA, pressedA)
            drawDpadArm(canvas, dpadCenter[0], dpadCenter[1], -arm, 0f, arm, len, LibretroPad.DOWN, baseA, pressedA)
            drawDpadArm(canvas, dpadCenter[0], dpadCenter[1], -len, -arm, 0f, arm, LibretroPad.LEFT, baseA, pressedA)
            drawDpadArm(canvas, dpadCenter[0], dpadCenter[1], 0f, -arm, len, arm, LibretroPad.RIGHT, baseA, pressedA)

            // 动作键 ○/×/△/□
            val oldSize = textPaint.textSize
            for (btn in faceButtons) {
                val active = (activeMask and btn.bit) != 0
                fillPaint.color = if (active) {
                    Color.argb(pressedA, Color.red(btn.accent), Color.green(btn.accent), Color.blue(btn.accent))
                } else {
                    Color.argb(baseA, 28, 30, 42)
                }
                strokePaint.color = Color.argb(strokeA, Color.red(btn.accent), Color.green(btn.accent), Color.blue(btn.accent))
                canvas.drawCircle(btn.cx, btn.cy, btn.r, fillPaint)
                canvas.drawCircle(btn.cx, btn.cy, btn.r, strokePaint)
                textPaint.color = Color.argb(strokeA, 255, 255, 255)
                textPaint.textSize = btn.r * 0.92f
                val ty = btn.cy - (textPaint.descent() + textPaint.ascent()) * 0.5f
                canvas.drawText(btn.label, btn.cx, ty, textPaint)
            }

            // L1 / R1 / SELECT / START
            for (btn in shoulderButtons) {
                val active = (activeMask and btn.bit) != 0
                fillPaint.color = if (active) {
                    Color.argb(pressedA, 110, 150, 220)
                } else {
                    Color.argb(baseA, 28, 30, 42)
                }
                strokePaint.color = Color.argb(strokeA, 210, 220, 235)
                val rad = btn.rect.height() * 0.42f
                canvas.drawRoundRect(btn.rect, rad, rad, fillPaint)
                canvas.drawRoundRect(btn.rect, rad, rad, strokePaint)
                textPaint.textSize = btn.rect.height() * 0.42f
                textPaint.color = Color.argb(strokeA, 255, 255, 255)
                val ty = btn.rect.centerY() - (textPaint.descent() + textPaint.ascent()) * 0.5f
                canvas.drawText(btn.label, btn.rect.centerX(), ty, textPaint)
            }
            textPaint.textSize = oldSize
        }

        private fun drawDpadArm(
            canvas: Canvas, cx: Float, cy: Float,
            l: Float, t: Float, r: Float, b: Float,
            bit: Int, baseA: Int, pressedA: Int,
        ) {
            val active = (activeMask and bit) != 0
            fillPaint.color = if (active) {
                Color.argb(pressedA, 110, 165, 255)
            } else {
                Color.argb(baseA, 50, 56, 72)
            }
            dpadPath.reset()
            dpadPath.addRoundRect(RectF(cx + l, cy + t, cx + r, cy + b), 12f, 12f, Path.Direction.CW)
            canvas.drawPath(dpadPath, fillPaint)
        }

        override fun onTouchEvent(event: MotionEvent): Boolean {
            if (!controlsVisible) return false
            val action = event.actionMasked
            val idx = event.actionIndex

            when (action) {
                MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN -> {
                    val pid = event.getPointerId(idx)
                    val m = hitTest(event.getX(idx), event.getY(idx))
                    if (m != 0) {
                        pointerMasks[pid] = m
                        rebuildMask()
                        return true
                    }
                    return false
                }
                MotionEvent.ACTION_MOVE -> {
                    var changed = false
                    for (i in 0 until event.pointerCount) {
                        val pid = event.getPointerId(i)
                        if (pointerMasks.containsKey(pid)) {
                            val m = hitTest(event.getX(i), event.getY(i))
                            if (pointerMasks[pid] != m) {
                                pointerMasks[pid] = m
                                changed = true
                            }
                        }
                    }
                    if (changed) rebuildMask()
                    return pointerMasks.isNotEmpty()
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_POINTER_UP -> {
                    val pid = event.getPointerId(idx)
                    if (pointerMasks.remove(pid) != null) {
                        rebuildMask()
                        return true
                    }
                }
                MotionEvent.ACTION_CANCEL -> {
                    if (pointerMasks.isNotEmpty()) {
                        pointerMasks.clear()
                        rebuildMask()
                        return true
                    }
                }
            }
            return super.onTouchEvent(event)
        }

        private fun hitTest(x: Float, y: Float): Int {
            var mask = 0
            // 十字键支持八方向滑动
            val dx = x - dpadCenter[0]
            val dy = y - dpadCenter[1]
            val dist = kotlin.math.hypot(dx, dy)
            if (dist <= dpadRadius * 1.28f && dist >= dpadRadius * 0.16f) {
                val angle = Math.toDegrees(kotlin.math.atan2(dy.toDouble(), dx.toDouble()))
                if (angle in -67.5..-22.5 || angle in -112.5..-67.5 || angle in -157.5..-112.5) {
                    mask = mask or LibretroPad.UP
                }
                if (angle in 22.5..67.5 || angle in 67.5..112.5 || angle in 112.5..157.5) {
                    mask = mask or LibretroPad.DOWN
                }
                if (angle <= -112.5 || angle >= 112.5) {
                    mask = mask or LibretroPad.LEFT
                }
                if (angle in -67.5..67.5) {
                    mask = mask or LibretroPad.RIGHT
                }
            }
            for (btn in faceButtons) {
                if (kotlin.math.hypot(x - btn.cx, y - btn.cy) <= btn.r * 1.22f) {
                    mask = mask or btn.bit
                }
            }
            for (btn in shoulderButtons) {
                val pad = 14f
                if (x >= btn.rect.left - pad && x <= btn.rect.right + pad &&
                    y >= btn.rect.top - pad && y <= btn.rect.bottom + pad
                ) {
                    mask = mask or btn.bit
                }
            }
            return mask
        }

        private fun rebuildMask() {
            var combined = 0
            for (m in pointerMasks.values) {
                combined = combined or m
            }
            emitMask(combined)
        }

        private fun emitMask(next: Int) {
            if (next != activeMask) {
                activeMask = next
                onMaskChanged(next)
                invalidate()
            }
        }
    }
}
