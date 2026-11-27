package com.example.apptest

import android.content.Context
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private val channelName = "adam/ip_history"

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val prefs = applicationContext.getSharedPreferences("adam_prefs", Context.MODE_PRIVATE)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, channelName)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "get" -> {
                        val raw = prefs.getString("recent_ips", null)
                        result.success(raw)
                    }
                    "set" -> {
                        val raw = call.argument<String>("value") ?: "[]"
                        prefs.edit().putString("recent_ips", raw).apply()
                        result.success(true)
                    }
                    else -> result.notImplemented()
                }
            }
    }
}
