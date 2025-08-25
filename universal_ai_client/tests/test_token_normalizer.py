# universal_ai_client/tests/test_token_normalizer.py
from universal_ai_client.token_normalizer import TokenNormalizer

def test_overlap_dedupe():
    t = TokenNormalizer()
    assert t.feed("Hel") == "Hel"
    assert t.feed("ello") == "lo"  # 'Hel' + 'lo' -> Hello
    assert t.feed(" world") == " world"
    assert t.feed("d!") == "!"
