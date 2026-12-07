# Part of Odoo. See LICENSE file for full copyright and licensing details.
"""Pure text helpers for rule-based equipment categorization.

They hold no ORM code so that the matching behaviour can be tested on its own.
"""
import re
import unicodedata

# NFKD leaves these letters intact, so they are mapped by hand.
_SPECIAL_LETTERS = str.maketrans({'ł': 'l', 'Ł': 'L', 'ø': 'o', 'Ø': 'O', 'đ': 'd', 'Đ': 'D', 'ß': 'ss'})
_SEPARATORS = re.compile(r'[^0-9a-z]+')


def normalize(text):
    """ Lowercase ``text``, strip accents and turn every run of other characters
    (spaces, tabs, dashes, slashes...) into one space: "ŚRUBOKRĘT\\tKing-Tony"
    becomes "srubokret king tony". """
    if not text:
        return ''
    text = unicodedata.normalize('NFKD', text.translate(_SPECIAL_LETTERS))
    text = ''.join(char for char in text if not unicodedata.combining(char)).lower()
    return _SEPARATORS.sub(' ', text).strip()


def parse_keywords(keywords):
    """ Split a comma-separated keyword list into normalized stems. """
    stems = (normalize(keyword) for keyword in (keywords or '').split(','))
    return [stem for stem in stems if stem]


def matches(normalized_text, stems):
    """ Whether one of ``stems`` starts a word of ``normalized_text``.

    Matching at the start of a word lets a stem cover its inflections ("klucz"
    matches "kluczy") without hits inside other words ("miar" must not match
    "suwmiarka"). A multi-word stem must match consecutive words. """
    padded = ' %s' % normalized_text
    return any(' %s' % stem in padded for stem in stems)
