package uz.dehqondan.dehqondan_xaridorgacha

import android.content.Intent
import android.net.Uri
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity: FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "uz.dehqondan/links")
            .setMethodCallHandler { call, result ->
                if (call.method != "openTelegram") {
                    result.notImplemented()
                } else {
                    try {
                        try {
                            startActivity(Intent(Intent.ACTION_VIEW,
                                Uri.parse("tg://resolve?domain=DehqondanXaridorgacha_bot")))
                        } catch (_: android.content.ActivityNotFoundException) {
                            startActivity(Intent(Intent.ACTION_VIEW,
                                Uri.parse("https://t.me/DehqondanXaridorgacha_bot")))
                        }
                        result.success(null)
                    } catch (e: Exception) {
                        result.error("OPEN_FAILED", "Telegram manzilini ochib bo‘lmadi", null)
                    }
                }
            }
    }
}
