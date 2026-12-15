from rai_commerce_agent.commerce_agent_shop.textmatch import normalise, score, split_aliases, tokens


def test_normalise_handles_case_digits_spaces_and_zero_width():
    assert normalise("  Blue   SHIRT ") == "blue shirt"
    assert normalise("সাইজ ৪২") == "সাইজ 42"
    assert normalise("ক‍ষ") == normalise("কষ")
    assert normalise(None) == ""


def test_aliases_split_on_lines_pipes_semicolons():
    assert split_aliases("শার্ট\nshirt | tee;polo") == ["শার্ট", "shirt", "tee", "polo"]
    assert split_aliases("") == []


def test_exact_alias_beats_exact_name_beats_partial():
    aliases = ["শার্ট", "tee"]
    assert score("শার্ট", "SKU1", "Blue Shirt", aliases) == 100
    assert score("blue shirt", "SKU1", "Blue Shirt", aliases) == 90
    assert score("shirt", "SKU1", "Blue Shirt", aliases) in (50, 70)
    assert score("SKU1", "SKU1", "Blue Shirt", aliases) == 100


def test_bangla_and_latin_queries_match_their_own_script():
    aliases = ["নীল শার্ট"]
    assert score("নীল", "SKU1", "Blue Shirt", aliases) > 0  # Bangla token inside a Bangla alias
    assert score("blue", "SKU1", "Blue Shirt", aliases) > 0  # Latin token in the English name
    assert score("নীল", "SKU2", "Red Shirt", []) == 0  # no transliteration is guessed


def test_unrelated_and_empty_queries_score_zero():
    assert score("laptop", "SKU1", "Blue Shirt", ["tee"]) == 0
    assert score("", "SKU1", "Blue Shirt", []) == 0
    assert score("   ", "SKU1", "Blue Shirt", []) == 0


def test_tokens_split_on_punctuation():
    assert tokens("Blue-Shirt, XL") == ["blue", "shirt", "xl"]


def test_mask_phone_keeps_only_the_last_three_digits():
    from rai_commerce_agent.commerce_agent_shop.phones import mask_phone

    assert mask_phone("+880 1711-000111") == "***111"
    assert mask_phone("123") is None and mask_phone(None) is None and mask_phone("") is None
