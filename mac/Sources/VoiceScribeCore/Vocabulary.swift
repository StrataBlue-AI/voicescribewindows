// Custom vocabulary: names and jargon the model should get right.
// A port of the Windows app's vocabulary.py, with the same rules.
//
// Each line is either a term ("StrataBlue") or an explicit replacement
// ("strata blue => StrataBlue", "->" works too). Lines starting with # are
// comments. After transcription every rule is applied in order, matching
// whole words in any casing:
//
//   "StrataBlue" also fixes "stratablue", "Strata Blue", "strata-blue"
//   "Open AI"    also fixes "openai", "open-ai"
//
// Parakeet has no prompt input, so (as on Windows) it relies on this
// replacement pass alone.

import Foundation

public struct Vocabulary {
    /// UserDefaults key holding the vocabulary text, one entry per line.
    public static let defaultsKey = "vocabulary"

    public struct Rule {
        public let pattern: NSRegularExpression
        public let replacement: String
    }

    /// The correct spellings, e.g. for a Whisper prompt.
    public let terms: [String]
    public let rules: [Rule]

    public var isEmpty: Bool { rules.isEmpty }

    /// Parse the Settings text box: one entry per line.
    public init(text: String) {
        self.init(entries: text.components(separatedBy: .newlines))
    }

    public init(entries: [String]) {
        var terms: [String] = []
        var rules: [Rule] = []
        for raw in entries {
            let entry = raw.trimmingCharacters(in: .whitespaces)
            if entry.isEmpty || entry.hasPrefix("#") { continue }

            if let parts = Self.splitArrow(entry), !parts.wrong.isEmpty, !parts.right.isEmpty {
                if let pattern = Self.phrasePattern(parts.wrong) {
                    rules.append(Rule(pattern: pattern, replacement: parts.right))
                    terms.append(parts.right)
                }
                continue
            }
            if let pattern = Self.termPattern(entry) {
                rules.append(Rule(pattern: pattern, replacement: entry))
                terms.append(entry)
            }
        }
        self.terms = terms
        self.rules = rules
    }

    public func apply(to text: String) -> String {
        var result = text
        for rule in rules {
            let range = NSRange(result.startIndex..., in: result)
            result = rule.pattern.stringByReplacingMatches(
                in: result, range: range,
                withTemplate: NSRegularExpression.escapedTemplate(for: rule.replacement))
        }
        return result
    }

    // MARK: Patterns

    private static let arrow = try! NSRegularExpression(pattern: #"\s*(?:=>|->)\s*"#)

    /// Split "wrong => right" at the first arrow.
    private static func splitArrow(_ entry: String) -> (wrong: String, right: String)? {
        let ns = entry as NSString
        guard let match = arrow.firstMatch(in: entry, range: NSRange(location: 0, length: ns.length)) else {
            return nil
        }
        let wrong = ns.substring(to: match.range.location)
        let right = ns.substring(from: match.range.location + match.range.length)
        return (wrong: wrong, right: right)
    }

    /// Whole-word, case-insensitive (Python's (?<!\w)...(?!\w) with re.IGNORECASE).
    private static func boundary(_ pattern: String) -> NSRegularExpression? {
        try? NSRegularExpression(pattern: #"(?<!\w)"# + pattern + #"(?!\w)"#, options: [.caseInsensitive])
    }

    /// An explicit phrase: its words may be joined by spaces or hyphens.
    private static func phrasePattern(_ phrase: String) -> NSRegularExpression? {
        let words = phrase.split(whereSeparator: { $0.isWhitespace }).map(String.init)
        guard !words.isEmpty else { return nil }
        return boundary(words.map(NSRegularExpression.escapedPattern(for:)).joined(separator: #"[\s\-]*"#))
    }

    private static let piecesPattern = try! NSRegularExpression(
        pattern: #"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+|[^\sA-Za-z\d]+"#)

    /// A term in any casing, plus split forms of CamelCase / multi-word terms.
    private static func termPattern(_ term: String) -> NSRegularExpression? {
        let ns = term as NSString
        let pieces = piecesPattern
            .matches(in: term, range: NSRange(location: 0, length: ns.length))
            .map { ns.substring(with: $0.range) }
        if pieces.count <= 1 {
            return boundary(NSRegularExpression.escapedPattern(for: term))
        }
        return boundary(pieces.map(NSRegularExpression.escapedPattern(for:)).joined(separator: #"[\s\-]?"#))
    }
}
