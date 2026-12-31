package com.shortanaliz.app

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast

class MainActivity : Activity() {

    private var webView: WebView? = null
    private var errorOverlay: View? = null
    private var errorDetail: TextView? = null
    private var filePathCallback: ValueCallback<Array<Uri>>? = null
    private var fileChooserMultiple = false

    private val prefs by lazy { getSharedPreferences("short_analiz", MODE_PRIVATE) }
    private val bgColor = Color.parseColor("#0B0D12")
    private val surfaceColor = Color.parseColor("#151923")
    private val accentColor = Color.parseColor("#7C5CFF")
    private val textColor = Color.parseColor("#F5F7FA")
    private val mutedColor = Color.parseColor("#9AA3B2")

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val saved = prefs.getString(KEY_SERVER, null)
        if (saved.isNullOrBlank()) showSetup() else showWeb(saved)
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

    private fun showSetup() {
        webView = null
        errorOverlay = null
        errorDetail = null

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(28), dp(28), dp(28), dp(28))
            setBackgroundColor(bgColor)
        }

        val title = TextView(this).apply {
            text = "Short Analiz"
            textSize = 28f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(textColor)
        }
        root.addView(title)

        val info = TextView(this).apply {
            text = "Önce bilgisayarında uygulamayı Docker Compose ile başlat. Sonra buraya sunucunun adresini gir.\nÖrnek: http://192.168.1.10:3000"
            textSize = 15f
            setTextColor(mutedColor)
            setLineSpacing(0f, 1.3f)
            setPadding(0, dp(14), 0, dp(20))
        }
        root.addView(info)

        val input = EditText(this).apply {
            hint = "http://192.168.1.10:3000"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            isSingleLine = true
            textSize = 16f
            setTextColor(textColor)
            setHintTextColor(mutedColor)
            setBackgroundColor(surfaceColor)
            setPadding(dp(14), dp(14), dp(14), dp(14))
            setText(prefs.getString(KEY_SERVER, "") ?: "")
        }
        root.addView(input, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))

        val connect = Button(this).apply {
            text = "Bağlan"
            textSize = 16f
            setTypeface(typeface, Typeface.BOLD)
            isAllCaps = false
            setTextColor(Color.WHITE)
            backgroundTintList = android.content.res.ColorStateList.valueOf(accentColor)
            stateListAnimator = null
        }
        val connectParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(52))
        connectParams.topMargin = dp(16)
        root.addView(connect, connectParams)

        connect.setOnClickListener {
            val url = normalizeUrl(input.text.toString())
            if (url == null) {
                Toast.makeText(this, "Geçerli bir adres gir. Örnek: http://192.168.1.10:3000", Toast.LENGTH_LONG).show()
            } else {
                prefs.edit().putString(KEY_SERVER, url).apply()
                showWeb(url)
            }
        }

        setContentView(root)
        webView?.destroy()
        webView = null
    }

    private fun normalizeUrl(raw: String): String? {
        var value = raw.trim()
        if (value.isEmpty()) return null
        if (!value.startsWith("http://", ignoreCase = true) && !value.startsWith("https://", ignoreCase = true)) {
            value = "http://$value"
        }
        value = value.trimEnd('/')
        val uri = Uri.parse(value)
        val host = uri.host
        if (host.isNullOrBlank()) return null
        return value
    }

    private fun showWeb(url: String) {
        val root = FrameLayout(this).apply { setBackgroundColor(bgColor) }

        val column = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }

        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(surfaceColor)
            setPadding(dp(14), 0, dp(8), 0)
        }
        val barTitle = TextView(this).apply {
            text = "Short Analiz"
            textSize = 15f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(textColor)
        }
        bar.addView(barTitle, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))

        val serverButton = Button(this).apply {
            text = "Sunucu"
            textSize = 12f
            isAllCaps = false
            setTextColor(textColor)
            backgroundTintList = android.content.res.ColorStateList.valueOf(surfaceColor)
            stateListAnimator = null
            setPadding(dp(10), 0, dp(10), 0)
            minWidth = 0
            minimumWidth = 0
        }
        serverButton.setOnClickListener { showSetup() }
        bar.addView(serverButton, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(36)))

        column.addView(bar, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(48)))

        val view = WebView(this).apply {
            setBackgroundColor(bgColor)
            settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                databaseEnabled = true
                mediaPlaybackRequiresUserGesture = false
                mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
                allowFileAccess = true
                useWideViewPort = true
                loadWithOverviewMode = true
                builtInZoomControls = false
                displayZoomControls = false
            }
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                    val uri = request.url
                    val scheme = uri.scheme?.lowercase()
                    if (scheme == "http" || scheme == "https") return false
                    try {
                        startActivity(Intent(Intent.ACTION_VIEW, uri))
                    } catch (_: ActivityNotFoundException) {
                    }
                    return true
                }

                override fun onPageFinished(view: WebView, finishedUrl: String) {
                    errorOverlay?.visibility = View.GONE
                }

                override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                    if (request.isForMainFrame) {
                        errorDetail?.text = "Adres: $url\n${error.description}"
                        errorOverlay?.visibility = View.VISIBLE
                    }
                }
            }
            webChromeClient = object : WebChromeClient() {
                override fun onShowFileChooser(
                    view: WebView,
                    callback: ValueCallback<Array<Uri>>,
                    params: FileChooserParams
                ): Boolean {
                    filePathCallback?.onReceiveValue(null)
                    filePathCallback = callback
                    fileChooserMultiple = params.mode == FileChooserParams.MODE_OPEN_MULTIPLE
                    val mimes = params.acceptTypes.filter { it.contains("/") }
                    val hasVideo = mimes.any { it.startsWith("video/") }
                    val intent = Intent(Intent.ACTION_GET_CONTENT).apply {
                        addCategory(Intent.CATEGORY_OPENABLE)
                        type = if (hasVideo) "video/*" else if (mimes.isNotEmpty()) mimes.first() else "*/*"
                        if (mimes.isNotEmpty()) putExtra(Intent.EXTRA_MIME_TYPES, mimes.toTypedArray())
                        if (fileChooserMultiple) putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
                    }
                    return try {
                        startActivityForResult(Intent.createChooser(intent, "Video seç"), REQ_FILE)
                        true
                    } catch (_: ActivityNotFoundException) {
                        filePathCallback = null
                        false
                    }
                }
            }
        }
        column.addView(view, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        root.addView(column, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))

        val overlay = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(bgColor)
            setPadding(dp(28), dp(28), dp(28), dp(28))
            visibility = View.GONE
        }
        val errorTitle = TextView(this).apply {
            text = "Sunucuya ulaşılamadı"
            textSize = 20f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(textColor)
            gravity = Gravity.CENTER
        }
        overlay.addView(errorTitle)
        val detail = TextView(this).apply {
            textSize = 13f
            setTextColor(mutedColor)
            gravity = Gravity.CENTER
            setLineSpacing(0f, 1.25f)
            setPadding(0, dp(10), 0, dp(18))
        }
        overlay.addView(detail)
        val retry = Button(this).apply {
            text = "Tekrar dene"
            isAllCaps = false
            setTextColor(Color.WHITE)
            backgroundTintList = android.content.res.ColorStateList.valueOf(accentColor)
            stateListAnimator = null
        }
        retry.setOnClickListener {
            overlay.visibility = View.GONE
            view.reload()
        }
        overlay.addView(retry, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(48)))
        val change = Button(this).apply {
            text = "Sunucu adresini değiştir"
            isAllCaps = false
            setTextColor(textColor)
            backgroundTintList = android.content.res.ColorStateList.valueOf(surfaceColor)
            stateListAnimator = null
        }
        change.setOnClickListener { showSetup() }
        val changeParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(48))
        changeParams.topMargin = dp(10)
        overlay.addView(change, changeParams)
        root.addView(overlay, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))

        errorOverlay = overlay
        errorDetail = detail

        webView?.destroy()
        webView = view
        setContentView(root)
        view.loadUrl(url)
    }

    override fun onBackPressed() {
        val view = webView
        if (view != null && view.canGoBack()) {
            view.goBack()
            return
        }
        super.onBackPressed()
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode == REQ_FILE) {
            val callback = filePathCallback
            filePathCallback = null
            if (callback == null) {
                super.onActivityResult(requestCode, resultCode, data)
                return
            }
            if (resultCode != RESULT_OK || data == null) {
                callback.onReceiveValue(null)
                return
            }
            val uris = ArrayList<Uri>()
            val clip: ClipData? = data.clipData
            if (clip != null && clip.itemCount > 0 && fileChooserMultiple) {
                for (i in 0 until clip.itemCount) uris.add(clip.getItemAt(i).uri)
            } else {
                data.data?.let { uris.add(it) }
            }
            for (uri in uris) {
                try {
                    contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
                } catch (_: SecurityException) {
                }
            }
            callback.onReceiveValue(if (uris.isEmpty()) null else uris.toTypedArray())
            return
        }
        super.onActivityResult(requestCode, resultCode, data)
    }

    override fun onDestroy() {
        filePathCallback?.onReceiveValue(null)
        filePathCallback = null
        webView?.destroy()
        webView = null
        super.onDestroy()
    }

    companion object {
        private const val KEY_SERVER = "server_url"
        private const val REQ_FILE = 1001
    }
}
