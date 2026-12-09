from povideas.ai import verify

TEXT = "Greg Abel said: “Warren taught us that integrity is the one asset you can never buy back.” He spoke on Monday."


def test_quote_found_despite_curly_quotes_case_and_spacing():
    assert verify.quote_in_text('"warren taught us that  integrity is the one asset"', TEXT)


def test_invented_or_improved_quote_is_rejected():
    assert not verify.quote_in_text("Integrity is the only asset you can never buy back", TEXT)


def test_ellipsis_joins_real_pieces_only():
    assert verify.quote_in_text("Warren taught us ... you can never buy back", TEXT)
    assert not verify.quote_in_text("Warren taught us ... money is everything", TEXT)


def test_tiny_quotes_do_not_count():
    assert not verify.quote_in_text("he", TEXT)


def test_long_quotes_are_refused():
    assert verify.short_enough("one two three")
    assert not verify.short_enough("word " * 41)


def test_speaker_must_be_named_in_the_article():
    assert verify.name_in_text("Greg Abel", TEXT)
    assert verify.name_in_text("Mr. Abel", TEXT)
    assert not verify.name_in_text("Tim Cook", TEXT)
