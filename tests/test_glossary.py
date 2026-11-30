import pytest
from dragonlens.glossary import Glossary


def test_word_boundaries_case_and_stages():
    g = Glossary(content='pre|Chief|John\npost|John|Főnök')
    assert g.apply('CHIEF and chiefdom', 'pre') == 'John and chiefdom'
    assert g.apply('John', 'post') == 'Főnök'


def test_longest_match_and_no_cascading():
    g = Glossary(content='pre|Master Chief|Spartan\npre|Chief|John\npre|Spartan|Wrong')
    assert g.apply('Master Chief, Chief.', 'pre') == 'Spartan, John.'


def test_unicode_and_literal_regex_characters():
    g = Glossary(content='post|tűzgolyó|fireball\npre|A+B|C')
    assert g.apply('TŰZGOLYÓ!', 'post') == 'fireball!'
    assert g.apply('A+B', 'pre') == 'C'


def test_invalid_line_has_line_number():
    with pytest.raises(ValueError, match='2'):
        Glossary(content='# comment\ninvalid')
