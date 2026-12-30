import Foundation
import Vision

// Read only a fresh simulator's signed-out screen locally. Retain no UI text.
let screenshot = URL(fileURLWithPath: CommandLine.arguments[1])
let role = CommandLine.arguments[2].lowercased()
let request = VNRecognizeTextRequest()
request.recognitionLanguages = ["en-US"]
request.recognitionLevel = .accurate
request.usesLanguageCorrection = false
request.usesCPUOnly = true
do {
    try VNImageRequestHandler(url: screenshot, options: [:]).perform([request])
} catch {
    exit(2)
}
let text = (request.results ?? []).compactMap {
    $0.topCandidates(1).first?.string.lowercased()
}.joined(separator: " ")
let expected = [role, "email", "password"]
let missing = expected.filter { !text.contains($0) }
if !missing.isEmpty {
    print("Waiting for " + missing.joined(separator: ", "))
    exit(1)
}
exit(0)
