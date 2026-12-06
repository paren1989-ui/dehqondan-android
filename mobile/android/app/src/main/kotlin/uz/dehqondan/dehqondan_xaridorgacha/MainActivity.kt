package uz.dehqondan.dehqondan_xaridorgacha

import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import androidx.core.content.FileProvider
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.io.IOException
import java.util.concurrent.Executors

class MainActivity : FlutterActivity() {
    private val files = Executors.newSingleThreadExecutor()
    private val botName = "DehqondanXaridorgacha_bot"

    private fun open(intent: Intent): Boolean = try {
        startActivity(intent)
        true
    } catch (_: ActivityNotFoundException) {
        false
    } catch (_: SecurityException) {
        false
    }

    override fun configureFlutterEngine(engine: FlutterEngine) {
        super.configureFlutterEngine(engine)
        MethodChannel(engine.dartExecutor.binaryMessenger, "uz.dehqondan.market/device")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "registration" -> {
                        val start = call.arguments as? String
                        if (start == null || !Regex("[A-Za-z0-9_-]{32}").matches(start)) {
                            result.error("invalid", "Havola yaroqsiz.", null)
                        } else {
                            val parameter = "v22_$start"
                            val opened = open(Intent(Intent.ACTION_VIEW, Uri.parse("tg://resolve?domain=$botName&start=$parameter"))) ||
                                open(Intent(Intent.ACTION_VIEW, Uri.parse("https://t.me/$botName?start=$parameter")))
                            result.success(opened)
                        }
                    }
                    "telegram" -> result.success(open(Intent(Intent.ACTION_VIEW,
                        Uri.parse("tg://resolve?domain=$botName"))))
                    "web" -> {
                        val url = "https://t.me/$botName"
                        result.success(call.arguments == url && open(Intent(Intent.ACTION_VIEW, Uri.parse(url))))
                    }
                    "pdf" -> {
                        val bytes = call.arguments as? ByteArray
                        if (bytes == null || bytes.isEmpty()) {
                            result.error("invalid_pdf", "PDF fayli bo‘sh.", null)
                        } else {
                            files.execute {
                                try {
                                    val dir = File(cacheDir, "receipts").apply { mkdirs() }
                                    val expiry = System.currentTimeMillis() - 24 * 60 * 60 * 1000L
                                    dir.listFiles()?.filter { it.lastModified() < expiry }?.forEach { it.delete() }
                                    val pdf = File.createTempFile("chek-", ".pdf", dir)
                                    pdf.writeBytes(bytes)
                                    val uri = FileProvider.getUriForFile(this, "$packageName.receipts", pdf)
                                    val intent = Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/pdf")
                                        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                    runOnUiThread {
                                        if (open(intent)) result.success(null)
                                        else result.error("no_reader", "PDF o‘quvchi topilmadi.", null)
                                    }
                                } catch (_: IOException) {
                                    runOnUiThread { result.error("pdf_write", "Chekni ochib bo‘lmadi.", null) }
                                }
                            }
                        }
                    }
                    else -> result.notImplemented()
                }
            }
    }

    override fun onDestroy() {
        files.shutdown()
        super.onDestroy()
    }
}
