// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "VoiceScribe",
    platforms: [
        .macOS(.v14)
    ],
    products: [
        .executable(name: "VoiceScribe", targets: ["VoiceScribe"])
    ],
    dependencies: [
        .package(url: "https://github.com/argmaxinc/WhisperKit.git", from: "0.8.0"),
        .package(url: "https://github.com/exPHAT/SwiftWhisper.git", branch: "master"),
        // Parakeet TDT on Core ML (Apple Silicon); needs macOS 14
        .package(url: "https://github.com/FluidInference/FluidAudio.git", from: "0.18.5")
    ],
    targets: [
        .target(
            name: "VoiceScribeCore",
            path: "Sources/VoiceScribeCore"
        ),
        .executableTarget(
            name: "VoiceScribe",
            dependencies: [
                "WhisperKit",
                "SwiftWhisper",
                .product(name: "FluidAudio", package: "FluidAudio"),
                "VoiceScribeCore"
            ],
            path: "Sources/VoiceScribe",
            resources: [
                .copy("../../Resources")
            ]
        ),
        .testTarget(
            name: "VoiceScribeTests",
            dependencies: ["VoiceScribeCore"],
            path: "Tests/VoiceScribeTests"
        )
    ]
)
