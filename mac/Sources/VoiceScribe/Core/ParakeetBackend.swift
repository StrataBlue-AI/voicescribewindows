// Parakeet speech recognition through FluidAudio (Core ML, Apple Silicon).
//
// Kept in its own file so FluidAudio's type names never meet WhisperKit's in
// TranscriptionEngine.swift. Uses Parakeet Ultra: a post-trained Parakeet TDT
// 0.6B v3 with the same 25 European languages and built-in punctuation, more
// accurate than v3 at the same speed (FluidAudio's ParakeetUltra.md).

#if arch(arm64)
import FluidAudio
import Foundation

final class ParakeetBackend: @unchecked Sendable {
    static let version: AsrModelVersion = .ultra
    private static let sampleRate = 16_000

    /// Where FluidAudio keeps the model (~/Library/Application Support/FluidAudio/Models/...).
    static var modelDirectory: URL {
        AsrModels.defaultCacheDirectory(for: version)
    }

    /// True only when every model file is complete (not a half-finished download).
    static var isDownloaded: Bool {
        AsrModels.modelsExist(at: modelDirectory, version: version)
    }

    static func download(progress: @escaping @Sendable (Double) -> Void) async throws {
        _ = try await AsrModels.download(version: version, progressHandler: { update in
            progress(update.fractionCompleted)
        })
    }

    /// Loads the downloaded model. The first load after install compiles it for
    /// the Neural Engine, which takes ~15 s; later loads take ~2 s.
    static func load() async throws -> ParakeetBackend {
        // Already downloaded, so this only loads (no network).
        let models = try await AsrModels.downloadAndLoad(version: version)
        let manager = AsrManager(config: .default)
        try await manager.loadModels(models)
        return ParakeetBackend(manager: manager)
    }

    private let manager: AsrManager

    private init(manager: AsrManager) {
        self.manager = manager
    }

    /// 16 kHz mono samples in, text with punctuation out.
    func transcribe(_ samples: [Float]) async throws -> String {
        // Pad very short clips to one second; the model wants at least that much.
        var audio = samples
        if audio.count < Self.sampleRate {
            audio += [Float](repeating: 0, count: Self.sampleRate - audio.count)
        }
        var state = TdtDecoderState.make(decoderLayers: await manager.decoderLayerCount)
        let result = try await manager.transcribe(audio, decoderState: &state)
        return result.text.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
#endif
