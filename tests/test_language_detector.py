from app.language_detector import LanguageDetector


def test_detects_supported_languages_and_rejects_short_ambiguous_text():
    detector = LanguageDetector()
    assert detector.detect("这款假发有HD蕾丝吗").language == "zh-CN"
    assert detector.detect("Does this wig have HD lace?").language == "en"
    assert detector.detect("¿Esta peluca tiene encaje HD?").language == "es"
    assert detector.detect("123").language == "unknown"


def test_short_chat_replies_default_to_english_with_low_confidence():
    detector = LanguageDetector()
    for text in ("OK", "Thank you", "Please pass to human colleague"):
        result = detector.detect(text)
        assert result.language == "en"
        assert result.confidence < 0.80
