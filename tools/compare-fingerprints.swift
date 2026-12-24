// Tells whether two fingerprints (ShazamKit signature files) are of the same song, without any sound:
//   swiftc -O compare-fingerprints.swift -o compare && ./compare a.sig b.sig
// A custom catalog takes at most 12 s at once, so one of them is compared in 5 s pieces.
import Foundation
import ShazamKit

guard CommandLine.arguments.count == 3 else { print("compare a.sig b.sig"); exit(2) }
func read(_ path: String) throws -> SHSignature {
    let signature = try SHSignature(dataRepresentation: Data(contentsOf: URL(fileURLWithPath: path)))
    // A damaged file can still be read, but with no length.
    guard (5...240).contains(signature.duration) else { throw CocoaError(.fileReadCorruptFile) }
    return signature
}
let sent = try read(CommandLine.arguments[1]), known = try read(CommandLine.arguments[2])
let catalog = SHCustomCatalog()
try catalog.addReferenceSignature(known, representing: [SHMediaItem(properties: [.title: "known"])])
let session = SHSession(catalog: catalog)
var pieces = 0, shifts: [Double] = []
for try await piece in try sent.slices(from: 0, duration: 5, stride: 5) {
    if case .match(let match) = await session.result(from: piece), let item = match.mediaItems.first {
        shifts.append(Double(pieces) * 5 - item.matchOffset)
    }
    pieces += 1
}
shifts.sort()
let middle = shifts.isEmpty ? 0 : shifts[shifts.count / 2]
let agreeing = shifts.filter { abs($0 - middle) < 0.35 }.count
print(String(format: "%@: %d of %d pieces agree, %.2f s apart", agreeing * 3 >= pieces * 2 ? "SAME" : "DIFFERENT", agreeing, pieces, middle))
