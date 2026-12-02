"""A compact, syntax-oriented JSON5 grammar for FuzzingBook GrammarFuzzer.

Sources: https://spec.json5.org/ and ECMAScript 5.1 sections 7.6 and 7.8.
Names, comments, numbers and escapes are generated from character patterns.
Duplicate object names are allowed; record their handling separately.

The default raw alphabet is Latin-1 plus representatives of identifier categories,
line separators and supplementary Unicode. String escapes cover every UTF-16
code unit, including arbitrary surrogate pairs. This is NOT exhaustive coverage
of every raw Unicode spelling or every unquoted Unicode identifier.

Set FULL_UNICODE = True to enumerate all Unicode scalar values and all legal
BMP identifier escapes. That profile is much larger and slower for GrammarFuzzer.
Unicode categories come from Python's unicodedata version: pin Python in runs.
No length/depth bound is imposed here; the fuzzer supplies its own size budget.
"""

import unicodedata

FULL_UNICODE = False
_START_CATEGORIES = {"Lu", "Ll", "Lt", "Lm", "Lo", "Nl"}
_PART_CATEGORIES = _START_CATEGORIES | {"Mn", "Mc", "Nd", "Pc"}
_LINE_ENDS = "\n\r\u2028\u2029"

if FULL_UNICODE:
    _raw = [chr(n) for n in range(0x110000) if not 0xD800 <= n <= 0xDFFF]
else:
    _raw = [chr(n) for n in range(256)]
    for category in sorted(_PART_CATEGORIES):
        _raw.append(next(chr(n) for n in range(256, 0x10000)
                         if unicodedata.category(chr(n)) == category))
    _raw += ["\u2028", "\u2029", chr(0x10000)]
    _raw = list(dict.fromkeys(_raw))

_id_start = [c for c in _raw if c in "_$" or unicodedata.category(c) in _START_CATEGORIES]
_id_part = [c for c in _raw if c in "_$\u200c\u200d" or unicodedata.category(c) in _PART_CATEGORIES]
_id_part = list(dict.fromkeys(_id_part + ["\u200c", "\u200d"]))


def _identifier_escape(c):
    # Each hex letter can use either case; decoded characters remain valid here.
    return "\\u" + "".join(f"<hex-{d}>" if d in "abcdef" else d
                           for d in f"{ord(c):04x}")


JSON5_GRAMMAR = {
    "<start>": ["<gap><value><gap><eof-comment>"],
    "<value>": ["null", "true", "false", "<number>", "<string>", "<array>", "<object>"],

    # Whitespace/comments can appear between every pair of tokens.
    "<gap>": ["", "<trivia><gap>"],
    "<trivia>": ["<whitespace>", "<line-comment>", "<block-comment>"],
    "<whitespace>": list(dict.fromkeys(list(" \t\v\f\r\n\u2028\u2029\ufeff") +
                        [chr(n) for n in range(0x110000)
                         if unicodedata.category(chr(n)) == "Zs"])),
    "<line-end>": ["\n", "\r", "\r\n", "\u2028", "\u2029"],
    "<line-comment>": ["//<line-chars><line-end>"],
    "<eof-comment>": ["", "//<line-chars>"],
    "<line-chars>": ["", "<line-char><line-chars>"],
    "<line-char>": [c for c in _raw if c not in _LINE_ENDS],
    # A slash following a star closes the comment; nested comments aren't parsed.
    "<block-comment>": ["/*<block-rest>"],
    "<block-rest>": ["<block-char><block-rest>", "*<block-after-star>"],
    "<block-after-star>": ["/", "*<block-after-star>", "<block-other><block-rest>"],
    "<block-char>": [c for c in _raw if c != "*"],
    "<block-other>": [c for c in _raw if c not in "*/"],

    "<array>": ["[<gap>]", "[<gap><elements><trailing-comma>]"],
    "<elements>": ["<value><gap>", "<value><gap>,<gap><elements>"],
    "<object>": ["{<gap>}", "{<gap><members><trailing-comma>}"],
    "<members>": ["<member>", "<member>,<gap><members>"],
    "<member>": ["<key><gap>:<gap><value><gap>"],
    "<trailing-comma>": ["", ",<gap>"],
    "<key>": ["<string>", "<identifier>"],
    "<identifier>": ["<identifier-start><identifier-rest>"],
    "<identifier-start>": ["<id-start-char>", "<id-start-escape>"],
    "<identifier-rest>": ["", "<identifier-part><identifier-rest>"],
    "<identifier-part>": ["<id-part-char>", "<id-part-escape>"],
    "<id-start-char>": _id_start,
    "<id-part-char>": _id_part,
    "<id-start-escape>": [_identifier_escape(c) for c in _id_start if ord(c) <= 0xFFFF],
    "<id-part-escape>": [_identifier_escape(c) for c in _id_part if ord(c) <= 0xFFFF],

    "<number>": ["<sign><decimal>", "<sign><hex-number>", "<sign>Infinity", "<sign>NaN"],
    "<sign>": ["", "+", "-"],
    "<decimal>": ["<integer><exponent-opt>", "<integer>.<digits><exponent-opt>",
                  ".<digits-one><exponent-opt>"],
    "<integer>": ["0", "<nonzero><digits>"],
    "<digits>": ["", "<digit><digits>"],
    "<digits-one>": ["<digit><digits>"],
    "<digit>": list("0123456789"),
    "<nonzero>": list("123456789"),
    "<exponent-opt>": ["", "<exponent>"],
    "<exponent>": ["e<sign><digits-one>", "E<sign><digits-one>"],
    "<hex-number>": ["0x<hex-digits>", "0X<hex-digits>"],
    "<hex-digits>": ["<hex>", "<hex><hex-digits>"],
    "<hex>": list("0123456789") + [f"<hex-{c}>" for c in "abcdef"],
    **{f"<hex-{c}>": [c, c.upper()] for c in "abcdef"},

    "<string>": ['"<double-chars>"', "'<single-chars>'"],
    "<double-chars>": ["", "<double-char><double-chars>", "\\0<double-after-zero>"],
    "<single-chars>": ["", "<single-char><single-chars>", "\\0<single-after-zero>"],
    # Enforce the immediate lookahead restriction on \0 without limiting it to EOF.
    "<double-after-zero>": ["", "<double-nondigit><double-chars>", "\\0<double-after-zero>"],
    "<single-after-zero>": ["", "<single-nondigit><single-chars>", "\\0<single-after-zero>"],
    "<double-char>": ["<double-raw>", "<escape>"],
    "<single-char>": ["<single-raw>", "<escape>"],
    "<double-nondigit>": ["<double-raw-nondigit>", "<escape>"],
    "<single-nondigit>": ["<single-raw-nondigit>", "<escape>"],
    "<double-raw>": [c for c in _raw if c not in '\\"\r\n'],
    "<single-raw>": [c for c in _raw if c not in "\\'\r\n"],
    "<double-raw-nondigit>": [c for c in _raw if c not in '\\"\r\n0123456789'],
    "<single-raw-nondigit>": [c for c in _raw if c not in "\\'\r\n0123456789"],
    "<escape>": ["\\<simple-escape>", "\\<non-escape-char>",
                 "\\x<hex><hex>", "\\u<hex><hex><hex><hex>", "\\<line-end>"],
    "<simple-escape>": list("'\"\\bfnrtv"),
    "<non-escape-char>": [c for c in _raw if c not in "'\"\\bfnrtv0123456789xu" + _LINE_ENDS],
}

GRAMMAR = JSON5_GRAMMAR

