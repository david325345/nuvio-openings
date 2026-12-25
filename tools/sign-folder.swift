// Makes the fingerprint of every sound in a folder, four at a time, and prints one line of JSON for each.
//
//   swiftc -O tools/sign-folder.swift -o /tmp/sign-folder && /tmp/sign-folder <folder>
import AVFoundation
import CryptoKit
import ShazamKit

enum Failure: Error { case noSound }

/// A few sounds on AnimeThemes are 44.1 kHz.
func resampled(_ samples: [Float], from rate: Double, to format: AVAudioFormat) throws -> [Float] {
    guard !samples.isEmpty, let own = AVAudioFormat(standardFormatWithSampleRate: rate, channels: 1), let converter = AVAudioConverter(from: own, to: format),
          let whole = AVAudioPCMBuffer(pcmFormat: own, frameCapacity: AVAudioFrameCount(samples.count)),
          let part = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: 48_000) else { throw Failure.noSound }
    whole.frameLength = whole.frameCapacity
    samples.withUnsafeBufferPointer { whole.floatChannelData![0].update(from: $0.baseAddress!, count: samples.count) }
    var result: [Float] = [], given = false, status = AVAudioConverterOutputStatus.haveData
    while status == .haveData {
        var problem: NSError?
        status = converter.convert(to: part, error: &problem) { _, answer in
            answer.pointee = given ? .endOfStream : .haveData
            defer { given = true }
            return given ? nil : whole
        }
        if let problem { throw problem }
        result.append(contentsOf: UnsafeBufferPointer(start: part.floatChannelData![0], count: Int(part.frameLength)))
    }
    return result
}

/// The whole sound as 48 kHz in one channel, the way Nuvio hears an episode (the same as make-fingerprints).
func fingerprint(of file: URL) throws -> [String: Any] {
    let input = try AVAudioFile(forReading: file), channels = Int(input.processingFormat.channelCount)
    guard let part = AVAudioPCMBuffer(pcmFormat: input.processingFormat, frameCapacity: 48_000) else { throw Failure.noSound }
    var samples: [Float] = []
    while (try? input.read(into: part, frameCount: 48_000)) != nil, part.frameLength > 0 {
        for index in 0..<Int(part.frameLength) {
            var sum: Float = 0
            for channel in 0..<channels { sum += part.floatChannelData![channel][index] }
            samples.append(sum / Float(channels))
        }
    }
    let format = AVAudioFormat(standardFormatWithSampleRate: 48_000, channels: 1)!
    if input.processingFormat.sampleRate != 48_000 { samples = try resampled(samples, from: input.processingFormat.sampleRate, to: format) }
    guard !samples.isEmpty, let whole = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(samples.count)) else { throw Failure.noSound }
    whole.frameLength = whole.frameCapacity
    samples.withUnsafeBufferPointer { whole.floatChannelData![0].update(from: $0.baseAddress!, count: samples.count) }
    let generator = SHSignatureGenerator()
    try generator.append(whole, at: nil)
    let signature = generator.signature(), bytes = signature.dataRepresentation
    // Has to be readable again, and as long as the sound.
    let seconds = Double(samples.count) / 48_000
    guard abs(try SHSignature(dataRepresentation: bytes).duration - seconds) < 1 else { throw Failure.noSound }
    return ["seconds": (seconds * 100).rounded() / 100, "signature": bytes.base64EncodedString(),
            "sha256": SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()]
}

let folder = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil).filter { $0.pathExtension == "ogg" }
    .sorted { $0.lastPathComponent < $1.lastPathComponent }
let workers = 4, printing = NSLock()
DispatchQueue.concurrentPerform(iterations: workers) { worker in
    for index in stride(from: worker, to: files.count, by: workers) {
        autoreleasepool {
            var line: [String: Any]
            do { line = try fingerprint(of: files[index]) } catch { line = ["error": "\(error)"] }
            line["name"] = files[index].lastPathComponent
            let text = (try? JSONSerialization.data(withJSONObject: line, options: [.sortedKeys, .withoutEscapingSlashes])) ?? Data()
            printing.withLock { FileHandle.standardOutput.write(text + Data("\n".utf8)) }
        }
    }
}
