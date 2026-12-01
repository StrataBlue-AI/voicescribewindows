import XCTest
@testable import VoiceScribeCore

/// Expected outputs come from the Windows app's vocabulary.py, so both apps
/// fix the same words the same way.
final class VocabularyTests: XCTestCase {

    private func fix(_ entries: [String], _ text: String) -> String {
        Vocabulary(entries: entries).apply(to: text)
    }

    func testCamelCaseTermMatchesSplitForms() {
        XCTAssertEqual(fix(["StrataBlue"], "we use strata blue, Strata-Blue and stratablue."),
                       "we use StrataBlue, StrataBlue and StrataBlue.")
    }

    func testMultiWordTermMatchesJoinedForms() {
        XCTAssertEqual(fix(["Open AI"], "openai and open-ai and Open Ai"),
                       "Open AI and Open AI and Open AI")
    }

    func testExplicitReplacementIgnoresCase() {
        XCTAssertEqual(fix(["gonna => going to"], "I am Gonna go, GONNA win"),
                       "I am going to go, going to win")
    }

    func testBothArrowsAndHyphenatedPhrases() {
        XCTAssertEqual(fix(["ClickUp -> ClickUp", "pipe drive => Pipedrive"], "log it in click up and pipe-drive"),
                       "log it in click up and Pipedrive")
    }

    func testWholeWordsOnlyAndSkipsCommentsAndBlanks() {
        XCTAssertEqual(fix(["# note", "", "  ", "Kai"], "Kai and Kaiser and kai."),
                       "Kai and Kaiser and Kai.")
    }

    func testReplacementIsLiteral() {
        XCTAssertEqual(fix(["cost => $1 dollar"], "the cost is low"), "the $1 dollar is low")
    }

    func testLowerCamelAndDigits() {
        XCTAssertEqual(fix(["iPhone"], "my iphone and i phone"), "my iPhone and iPhone")
        XCTAssertEqual(fix(["GPT4"], "gpt 4 and GPT-4"), "GPT4 and GPT4")
    }

    func testTermsAndTextInit() {
        let vocab = Vocabulary(text: "StrataBlue\n\npipe drive => Pipedrive\n# skip")
        XCTAssertEqual(vocab.terms, ["StrataBlue", "Pipedrive"])
        XCTAssertEqual(vocab.rules.count, 2)
        XCTAssertTrue(Vocabulary(text: "").isEmpty)
    }
}
