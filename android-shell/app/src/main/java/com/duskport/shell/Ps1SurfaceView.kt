package com.duskport.shell

import android.content.Context
import android.opengl.GLSurfaceView
import javax.microedition.khronos.egl.EGLConfig
import javax.microedition.khronos.opengles.GL10

/**
 * PS1 OpenGL ES 2.0 渲染表面：仅在有新帧提交时刷新渲染。
 */
class Ps1SurfaceView(context: Context) : GLSurfaceView(context), GLSurfaceView.Renderer {

    init {
        setEGLContextClientVersion(2)
        preserveEGLContextOnPause = true
        setRenderer(this)
        renderMode = RENDERMODE_WHEN_DIRTY
    }

    override fun onSurfaceCreated(gl: GL10?, config: EGLConfig?) {
        if (Ps1LibretroBridge.isBridgeLoaded) {
            Ps1LibretroBridge.nativeGlInit()
        }
    }

    override fun onSurfaceChanged(gl: GL10?, width: Int, height: Int) {
        if (Ps1LibretroBridge.isBridgeLoaded) {
            Ps1LibretroBridge.nativeGlResize(width, height)
        }
    }

    override fun onDrawFrame(gl: GL10?) {
        if (Ps1LibretroBridge.isBridgeLoaded) {
            Ps1LibretroBridge.nativeGlRender()
        }
    }

    fun releaseGl() {
        queueEvent {
            if (Ps1LibretroBridge.isBridgeLoaded) {
                Ps1LibretroBridge.nativeGlRelease()
            }
        }
    }
}
