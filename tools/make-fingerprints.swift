// Makes the fingerprints of anime openings and endings: downloads each one's sound from
// AnimeThemes.moe, keeps only its ShazamKit signature and throws the sound away. Everything
// AnimeThemes says about the anime is kept next to the signatures.
//
//   swiftc -O tools/make-fingerprints.swift -o /tmp/make-fingerprints
//   /tmp/make-fingerprints <folder> [--first-opening] [--check] [--most N] <MyAnimeList id>…
//
//   --first-opening  only one opening of each anime
//   --check          makes a worse copy of each sound and looks whether it is recognized
//   --most N         downloads at most N sounds (30 unless told otherwise)
//
// AnimeThemes' rules (read 2026-12-24): 90 questions a minute; a handful of sounds may be downloaded
// from the site, hundreds have to come from their "Full Backup"; no commercial or competing use.
// So: one question for up to 20 anime, one sound at a time with a pause, never the same sound twice.
import AVFoundation
import CryptoKit
import ShazamKit

setvbuf(stdout, nil, _IOLBF, 0)
enum Failure: Error { case answer(Int), noAnswer, noSound }
typealias Object = [String: Any]

var arguments = Array(CommandLine.arguments.dropFirst()), most = 30
func flag(_ name: String) -> Bool {
    guard let index = arguments.firstIndex(of: name) else { return false }
    arguments.remove(at: index)
    return true
}
let onlyFirst = flag("--first-opening"), checks = flag("--check")
if let index = arguments.firstIndex(of: "--most"), arguments.indices.contains(index + 1), let number = Int(arguments[index + 1]) {
    most = number
    arguments.removeSubrange(index...index + 1)
}
let ids = arguments.dropFirst().compactMap { Int($0) }
guard let path = arguments.first, !ids.isEmpty else { print("make-fingerprints <folder> [--first-opening] [--check] [--most N] <MyAnimeList id>…"); exit(2) }
let folder = URL(fileURLWithPath: path, isDirectory: true).appendingPathComponent("data/mal", isDirectory: true)
try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)

// MARK: AnimeThemes

func fetch(_ request: URLRequest) async throws -> (Data, HTTPURLResponse) {
    var request = request
    request.setValue("nuvio-openings/2", forHTTPHeaderField: "User-Agent")
    for isLast in [false, true] {
        guard let (data, response) = try await URLSession.shared.data(for: request) as? (Data, HTTPURLResponse) else { throw Failure.noAnswer }
        if response.statusCode == 429, !isLast {
            let wait = min(120, response.value(forHTTPHeaderField: "Retry-After").flatMap(Double.init) ?? 60)
            print("too fast for AnimeThemes, waiting \(Int(wait)) s")
            try await Task.sleep(for: .seconds(wait))
            continue
        }
        guard (200..<300).contains(response.statusCode) else { throw Failure.answer(response.statusCode) }
        return (data, response)
    }
    throw Failure.noAnswer
}

let query = """
query($id:[Int!]){filterAnimeByExternalSite(site:MAL,id:$id){
 id slug siteUrl title{romaji english native} synonyms{text language} format season year
 resourcesV2{site externalId link} series{nodes{title{romaji}}} studios{nodes{name}}
 themes{id type sequence slug group{name}
  song{title{romaji native} resourcesV2{site externalId link}} staff{alias role artist{name{main native}}}
  entries{id version episodes notes nsfw spoiler
   videos{nodes{id link source resolution overlap nc lyrics subbed uncen size tags audio{id link size}}}}}}}
"""

func anime(_ ids: [Int]) async throws -> [Object] {
    var request = URLRequest(url: URL(string: "https://rs.animethemes.moe/graphql")!)
    request.httpMethod = "POST"
    request.setValue("application/json", forHTTPHeaderField: "Content-Type")
    request.httpBody = try JSONSerialization.data(withJSONObject: ["query": query, "variables": ["id": ids]])
    let answer = try JSONSerialization.jsonObject(with: try await fetch(request).0) as? Object
    if let errors = answer?["errors"] { print("AnimeThemes says:", errors) }
    guard let found = (answer?["data"] as? Object)?["filterAnimeByExternalSite"] as? [Object] else { throw Failure.noAnswer }
    return found
}

func number(_ site: String, of anime: Object) -> Int? {
    (anime["resourcesV2"] as? [Object])?.first { $0["site"] as? String == site }?["externalId"] as? Int
}

/// The sounds of the anime's openings and endings, each once. A group is a dub's or a cinema's version.
func sounds(of anime: Object) -> [(theme: String, audio: Object)] {
    var found: [(theme: String, audio: Object)] = [], seen: Set<Int> = []
    for theme in anime["themes"] as? [Object] ?? [] where ["OP", "ED"].contains(theme["type"] as? String) {
        if onlyFirst, theme["type"] as? String != "OP" || !(theme["group"] is NSNull) || !found.isEmpty { continue }
        for entry in theme["entries"] as? [Object] ?? [] {
            let videos = (entry["videos"] as? Object)?["nodes"] as? [Object] ?? []
            // The other videos of an entry have the same song in another picture.
            guard let audio = videos.lazy.compactMap({ $0["audio"] as? Object }).first, let id = audio["id"] as? Int,
                  seen.insert(id).inserted else { continue }
            found.append((theme["slug"] as? String ?? "?", audio))
            if onlyFirst { break }
        }
    }
    return found
}

// MARK: Sound

let mono = AVAudioFormat(standardFormatWithSampleRate: 48_000, channels: 1)!

/// A file as 48 kHz in one channel, the way Nuvio hears an episode.
func samples(of file: URL) throws -> [Float] {
    let input = try AVAudioFile(forReading: file)
    let part = AVAudioPCMBuffer(pcmFormat: input.processingFormat, frameCapacity: 48_000)!
    var samples: [Float] = []
    while (try? input.read(into: part, frameCount: 48_000)) != nil, part.frameLength > 0 {
        let channels = Int(part.format.channelCount)
        for index in 0..<Int(part.frameLength) {
            var sum: Float = 0
            for channel in 0..<channels { sum += part.floatChannelData![channel][index] }
            samples.append(sum / Float(channels))
        }
    }
    guard !samples.isEmpty, input.processingFormat.sampleRate == 48_000 else { throw Failure.noSound }
    return samples
}

func buffer(_ samples: [Float]) -> AVAudioPCMBuffer {
    let whole = AVAudioPCMBuffer(pcmFormat: mono, frameCapacity: AVAudioFrameCount(samples.count))!
    whole.frameLength = whole.frameCapacity
    samples.withUnsafeBufferPointer { whole.floatChannelData![0].update(from: $0.baseAddress!, count: samples.count) }
    return whole
}

func signature(of samples: [Float]) throws -> SHSignature {
    let generator = SHSignatureGenerator()
    try generator.append(buffer(samples), at: nil)
    return generator.signature()
}

/// As another release may sound: AAC, half as loud, beginning 1.3 s later.
func worseCopy(of sound: [Float], in file: URL) throws -> SHSignature {
    defer { try? FileManager.default.removeItem(at: file) }
    do {
        let settings: Object = [AVFormatIDKey: kAudioFormatMPEG4AAC, AVSampleRateKey: 48_000, AVNumberOfChannelsKey: 1, AVEncoderBitRateKey: 64_000]
        try AVAudioFile(forWriting: file, settings: settings).write(from: buffer(sound.dropFirst(62_400).map { $0 * 0.5 }))
    }
    return try signature(of: try samples(of: file))
}

/// What the page shows: every anime of the collection without the signatures.
func writeIndex() throws {
    let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil).filter { $0.pathExtension == "json" }
    var entries: [Object] = []
    for file in files {
        guard let whole = try JSONSerialization.jsonObject(with: Data(contentsOf: file)) as? Object, whole["format"] as? Int == 2,
              let anime = whole["anime"] as? Object, let kept = whole["sounds"] as? Object, let id = number("MAL", of: anime) else { continue }
        var songs: [Object] = [], places: [Int: Int] = [:]
        for theme in anime["themes"] as? [Object] ?? [] {
            for entry in theme["entries"] as? [Object] ?? [] {
                let videos = (entry["videos"] as? Object)?["nodes"] as? [Object] ?? []
                guard let audio = videos.lazy.compactMap({ ($0["audio"] as? Object)?["id"] as? Int }).first, let sound = kept["\(audio)"] as? Object else { continue }
                // Versions that differ only in the picture share one sound, and one line.
                if let place = places[audio] {
                    let both = [songs[place]["episodes"] as? String, entry["episodes"] as? String].compactMap { $0 }
                    songs[place]["episodes"] = both.count == 2 ? both.joined(separator: ", ") : NSNull()
                    continue
                }
                places[audio] = songs.count
                songs.append([
                    "slug": theme["slug"] ?? "", "version": entry["version"] ?? 1, "episodes": entry["episodes"] ?? NSNull(),
                    "group": (theme["group"] as? Object)?["name"] ?? NSNull(), "seconds": sound["seconds"] ?? 0,
                    "song": ((theme["song"] as? Object)?["title"] as? Object)?["romaji"] ?? NSNull(),
                    "bytes": (sound["signature"] as? String)?.count ?? 0
                ])
            }
        }
        let title = anime["title"] as? Object
        entries.append([
            "mal": id, "anilist": number("ANILIST", of: anime) as Any? ?? NSNull(), "anidb": number("ANIDB", of: anime) as Any? ?? NSNull(),
            "title": title?["romaji"] ?? "?", "english": title?["english"] ?? NSNull(), "native": title?["native"] ?? NSNull(),
            "synonyms": (anime["synonyms"] as? [Object] ?? []).compactMap { $0["text"] as? String },
            "year": anime["year"] ?? NSNull(), "season": anime["season"] ?? NSNull(), "songs": songs
        ])
    }
    entries.sort { ($0["year"] as? Int ?? 0, $1["mal"] as? Int ?? 0) > ($1["year"] as? Int ?? 0, $0["mal"] as? Int ?? 0) }
    try JSONSerialization.data(withJSONObject: entries, options: [.sortedKeys, .withoutEscapingSlashes])
        .write(to: folder.deletingLastPathComponent().appendingPathComponent("index.json"), options: .atomic)
}

// MARK: The run

var failures = 0, downloads = 0, made: [(name: String, signature: SHSignature, copy: SHSignature?)] = []
let system = "macOS " + ProcessInfo.processInfo.operatingSystemVersionString
let temporary = FileManager.default.temporaryDirectory
print(system)
for start in stride(from: 0, to: ids.count, by: 20) {
    let wanted = Array(ids[ids.startIndex + start..<min(ids.startIndex + start + 20, ids.endIndex)])
    let found = try await anime(wanted)
    for id in wanted {
        guard let anime = found.first(where: { number("MAL", of: $0) == id }) else { failures += 1; print("FAILED \(id): not in AnimeThemes"); continue }
        let file = folder.appendingPathComponent("\(id).json")
        let old = (try? JSONSerialization.jsonObject(with: Data(contentsOf: file))) as? Object
        var kept = old?["format"] as? Int == 2 ? old?["sounds"] as? Object ?? [:] : [:]
        let title = (anime["title"] as? Object)?["romaji"] as? String ?? "?"
        for (theme, audio) in sounds(of: anime) {
            guard let sound = audio["id"] as? Int, let link = (audio["link"] as? String).flatMap(URL.init) else { continue }
            // The same sound as last time isn't downloaded again.
            if let known = kept["\(sound)"] as? Object, known["bytesOfSound"] as? Int == audio["size"] as? Int { continue }
            guard downloads < most else { print("SKIPPED \(id) \(theme): \(most) sounds are enough for one run"); continue }
            downloads += 1
            do {
                let asked = Date()
                let (data, response) = try await fetch(URLRequest(url: link))
                let downloaded = Date()
                let place = temporary.appendingPathComponent("\(sound).\(link.pathExtension)")
                defer { try? FileManager.default.removeItem(at: place) }
                try data.write(to: place)
                let heard = try samples(of: place), signature = try signature(of: heard), ready = Date()
                let bytes = signature.dataRepresentation
                let hash = SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
                kept["\(sound)"] = [
                    "signature": bytes.base64EncodedString(), "sha256": hash, "seconds": (Double(heard.count) / 480).rounded() / 100,
                    "bytesOfSound": data.count, "etag": response.value(forHTTPHeaderField: "ETag") ?? "",
                    "soundFrom": response.value(forHTTPHeaderField: "Last-Modified") ?? "",
                    "made": ISO8601DateFormatter().string(from: ready), "madeOn": system
                ] as Object
                made.append(("\(id) \(theme)", signature, checks ? try worseCopy(of: heard, in: temporary.appendingPathComponent("\(sound).m4a")) : nil))
                print(String(format: "made %6d %@  %5.1f s, %.1f MB in %.2f s, fingerprint %d B in %.2f s  %@  ", id, theme, Double(heard.count) / 48_000,
                             Double(data.count) / 1_048_576, downloaded.timeIntervalSince(asked), bytes.count, ready.timeIntervalSince(downloaded), String(hash.prefix(12))) + title)
            } catch { failures += 1; print("FAILED \(id) \(theme): \(error)") }
            try await Task.sleep(for: .seconds(2))
        }
        let whole: Object = ["format": 2, "source": "AnimeThemes.moe", "anime": anime, "sounds": kept]
        try JSONSerialization.data(withJSONObject: whole, options: [.sortedKeys, .withoutEscapingSlashes]).write(to: file, options: .atomic)
    }
}
try writeIndex()
print("\(made.count) fingerprints made, \(failures) failed")

if checks {
    let catalog = SHCustomCatalog()
    for one in made { try catalog.addReferenceSignature(one.signature, representing: [SHMediaItem(properties: [.title: one.name])]) }
    let session = SHSession(catalog: catalog)
    var right = 0
    for one in made {
        guard let copy = one.copy else { continue }
        var pieces = 0, own = 0, others = 0
        for try await piece in try copy.slices(from: 0, duration: 5, stride: 5) {
            pieces += 1
            guard case .match(let match) = await session.result(from: piece), let name = match.mediaItems.first?.title else { continue }
            if name == one.name { own += 1 } else { others += 1 }
        }
        let isRight = others == 0 && own * 3 >= pieces * 2
        if isRight { right += 1 }
        print("\(isRight ? "right" : "WRONG") \(one.name): \(own) of \(pieces) pieces are its own, \(others) another's")
    }
    print("RESULT: \(right) of \(made.count) worse copies recognized")
    if right != made.count { failures += 1 }
}
exit(failures == 0 ? 0 : 1)
