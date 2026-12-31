from app.pipeline.spelling import check_text, normalize_tr, tokenize_words


def test_misspelling_dictionary_hits():
    hits = check_text("yanlız birşey yada şuan herkez gelicek")
    pairs = {(hit.wrong.lower(), hit.suggestion) for hit in hits}
    assert ("yanlız", "yalnız") in pairs
    assert ("birşey", "bir şey") in pairs
    assert ("yada", "ya da") in pairs
    assert ("şuan", "şu an") in pairs
    assert ("herkez", "herkes") in pairs
    assert ("gelicek", "gelecek") in pairs


def test_known_words_are_clean():
    hits = check_text("Bugün sizin için çok hızlı bir tarif hazırladım ve sonunda kaydetmeyi unutmayın")
    assert hits == []


def test_capitalized_numeric_and_short_words_skipped():
    # Cümle başındaki yüksek kesinlikli yazım yanlışı yine yakalanır.
    assert [hit.suggestion for hit in check_text("Yanlız bugün geldim")] == ["yalnız"]
    # Sözlükte olmayan büyük harfle başlayan özel ad, kısa kelime ve sayılar bayraklanmaz.
    assert check_text("Zümrütvadi 123 ABC a b cd") == []


def test_transcript_words_suppress_false_positive():
    # Sözlükte olmayan ama transkriptte geçen kelime yazım hatası sayılmaz.
    once = check_text("kahvemı")
    assert isinstance(once, list)
    suppressed = check_text("kahvemı", ["kahvemı"])
    assert suppressed == []


def test_tokenize_and_normalize_turkish():
    tokens = tokenize_words("İçin, çok güzel! dedi.")
    assert tokens == ["İçin", "çok", "güzel", "dedi"]
    assert normalize_tr("İÇİN") == "için"
    assert normalize_tr("GELİCEK") == "gelicek"
