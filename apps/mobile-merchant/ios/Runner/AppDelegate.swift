import Speech
import AVFoundation
import Flutter
import UIKit

@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate {
  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)
    guard let registrar = engineBridge.pluginRegistry.registrar(forPlugin: "MerchantDevices") else { return }
    let channel = FlutterMethodChannel(name: "dev.openbillx/merchant", binaryMessenger: registrar.messenger())
    let voice = VoiceSearch()
    channel.setMethodCallHandler { call, result in
      guard call.method == "speak" else { result(FlutterMethodNotImplemented); return }
      voice.start(result)
    }
  }
}

private final class VoiceSearch: NSObject {
  private let audio = AVAudioEngine()
  private var job: SFSpeechRecognitionTask?
  private var pending: FlutterResult?
  private var generation = 0
  private var installed = false
  private var active = false
  private var recognizer: SFSpeechRecognizer?

  override init() {
    super.init()
    NotificationCenter.default.addObserver(self, selector: #selector(background),
      name: UIApplication.didEnterBackgroundNotification, object: nil)
  }

  @objc private func background() { finish(nil, generation) }

  func start(_ result: @escaping FlutterResult) {
    guard pending == nil else { result(nil); return }
    generation += 1
    let ticket = generation
    pending = result
    SFSpeechRecognizer.requestAuthorization { status in
      DispatchQueue.main.async {
        guard ticket == self.generation else { return }
        guard status == .authorized else { self.finish(nil, ticket); return }
        AVAudioSession.sharedInstance().requestRecordPermission { allowed in
          DispatchQueue.main.async {
            guard allowed else { self.finish(nil, ticket); return }
            self.listen(ticket)
          }
        }
      }
    }
  }

  private func listen(_ ticket: Int) {
    guard ticket == generation else { return }
    guard UIApplication.shared.applicationState != .background,
          let engine = SFSpeechRecognizer(locale: .current), engine.isAvailable,
          engine.supportsOnDeviceRecognition else { finish(nil, ticket); return }
    recognizer = engine
    let request = SFSpeechAudioBufferRecognitionRequest()
    request.requiresOnDeviceRecognition = true
    request.shouldReportPartialResults = false
    do {
      let session = AVAudioSession.sharedInstance()
      try session.setCategory(.record, mode: .measurement)
      try session.setActive(true)
      active = true
      let input = audio.inputNode
      let format = input.outputFormat(forBus: 0)
      guard format.sampleRate > 0, format.channelCount > 0 else { finish(nil, ticket); return }
      input.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in request.append(buffer) }
      installed = true
      try audio.start()
      job = engine.recognitionTask(with: request) { value, error in
        DispatchQueue.main.async {
          if error != nil { self.finish(nil, ticket) }
          else if let value = value, value.isFinal {
            self.finish(value.bestTranscription.formattedString, ticket)
          }
        }
      }
      DispatchQueue.main.asyncAfter(deadline: .now()+6) {
        guard ticket == self.generation else { return }
        self.stopAudio()
        request.endAudio()
      }
      DispatchQueue.main.asyncAfter(deadline: .now()+12) { self.finish(nil, ticket) }
    } catch { finish(nil, ticket) }
  }

  private func stopAudio() {
    if installed {
      audio.stop()
      audio.inputNode.removeTap(onBus: 0)
      installed = false
    }
    if active {
      try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
      active = false
    }
  }

  private func finish(_ text: String?, _ ticket: Int) {
    guard generation == ticket, let result = pending else { return }
    generation += 1
    pending = nil
    stopAudio()
    job?.cancel()
    job = nil
    recognizer = nil
    result(text)
  }
}
