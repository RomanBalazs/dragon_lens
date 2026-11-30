from dragonlens.stabilizer import Stabilizer


def test_only_consecutive_identical_frames_emit():
    stable = Stabilizer(2)
    assert stable.feed('We need') is None
    assert stable.feed('We need help.') is None
    assert stable.feed('We need help.') == 'We need help.'
    assert stable.feed('We need help.') is None


def test_flickering_and_blank_reset_the_streak():
    stable = Stabilizer(2)
    for text in ('hello', 'help', 'hello', '', 'hello'):
        assert stable.feed(text) is None
    assert stable.feed('hello') == 'hello'


def test_whitespace_normalized_but_punctuation_is_preserved():
    stable = Stabilizer(2)
    assert stable.feed('  Hello\n world! ') is None
    assert stable.feed('Hello world!') == 'Hello world!'
    assert stable.feed('Hello world?') is None


def test_returning_subtitle_emits_again_for_cache():
    stable = Stabilizer(1)
    assert stable.feed('hello') == 'hello'
    assert stable.feed('') is None
    assert stable.feed('hello') == 'hello'
