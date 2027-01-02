package dev.openbillx.merchant

import android.Manifest
import android.bluetooth.BluetoothManager
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.util.UUID
import java.util.concurrent.Executors

class MainActivity : FlutterActivity() {
    private val main = Handler(Looper.getMainLooper())
    private val output = Executors.newSingleThreadExecutor()
    private var speech: SpeechRecognizer? = null
    private var recording: MethodChannel.Result? = null
    private var permission: Pair<String, MethodChannel.Result>? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "dev.openbillx/merchant")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "speak", "paired" -> {
                        val needed = if (call.method == "speak") Manifest.permission.RECORD_AUDIO
                            else if (Build.VERSION.SDK_INT >= 31) Manifest.permission.BLUETOOTH_CONNECT
                            else Manifest.permission.BLUETOOTH
                        when {
                            permission != null || recording != null -> result.error("busy", null, null)
                            checkSelfPermission(needed) == PackageManager.PERMISSION_GRANTED ->
                                granted(call.method, result)
                            else -> {
                                permission = call.method to result
                                requestPermissions(arrayOf(needed), 318)
                            }
                        }
                    }
                    "print" -> {
                        val data = call.argument<ByteArray>("data")
                        val id = call.argument<String>("id")
                        if (data == null || data.size !in 1..60000 || id == null) {
                            result.error("invalid", null, null)
                        } else output.execute {
                            // Revalidate the exact selected bond. Never auto-select or retry a write.
                            try {
                                val device = paired().single { it.address == id }
                                val spp = UUID.fromString("00001101-0000-1000-8000-00805f9b34fb")
                                device.createRfcommSocketToServiceRecord(spp).use { socket ->
                                    val abort = Runnable { runCatching { socket.close() } }
                                    main.postDelayed(abort, 15000)
                                    try {
                                        socket.connect()
                                        socket.outputStream.write(data)
                                        socket.outputStream.flush()
                                    } finally {
                                        main.removeCallbacks(abort)
                                    }
                                }
                                main.post { result.success(null) }
                            } catch (_: Exception) {
                                main.post { result.error("uncertain", null, null) }
                            }
                        }
                    }
                    else -> result.notImplemented()
                }
            }
    }

    private fun paired() = getSystemService(BluetoothManager::class.java)
        ?.adapter?.bondedDevices.orEmpty()

    override fun onRequestPermissionsResult(code: Int, names: Array<out String>, grants: IntArray) {
        super.onRequestPermissionsResult(code, names, grants)
        if (code != 318) return
        val (action, result) = permission ?: return
        permission = null
        if (grants.singleOrNull() == PackageManager.PERMISSION_GRANTED) granted(action, result)
        else result.error("denied", null, null)
    }

    private fun granted(action: String, result: MethodChannel.Result) {
        if (action == "paired") {
            try {
                result.success(paired().associate { it.address to (it.name ?: "Paired device") })
            } catch (_: Exception) { result.error("bluetooth", null, null) }
            return
        }
        recording = result
        try {
            if (Build.VERSION.SDK_INT < 31 || !SpeechRecognizer.isOnDeviceRecognitionAvailable(this)) {
                finishSpeech(null)
                return
            }
            val engine = SpeechRecognizer.createOnDeviceSpeechRecognizer(this)
            speech = engine
            engine.setRecognitionListener(object : RecognitionListener {
                override fun onResults(data: Bundle) {
                    if (speech === engine) finishSpeech(
                        data.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                    )
                }
                override fun onError(code: Int) { if (speech === engine) finishSpeech(null) }
                override fun onReadyForSpeech(params: Bundle?) {}
                override fun onBeginningOfSpeech() {}
                override fun onRmsChanged(rmsdB: Float) {}
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() {}
                override fun onPartialResults(results: Bundle?) {}
                override fun onEvent(type: Int, params: Bundle?) {}
            })
            main.postDelayed({ if (speech === engine) finishSpeech(null) }, 15000)
            engine.startListening(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
                putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            })
        } catch (_: Exception) { finishSpeech(null) }
    }

    private fun finishSpeech(text: String?) {
        val result = recording ?: return
        recording = null
        val engine = speech
        speech = null
        engine?.destroy()
        result.success(text)
    }

    override fun onStop() {
        finishSpeech(null)
        super.onStop()
    }

    override fun onDestroy() {
        permission?.second?.error("cancelled", null, null)
        permission = null
        output.shutdownNow()
        super.onDestroy()
    }
}
