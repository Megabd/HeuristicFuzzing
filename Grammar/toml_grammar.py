"""General TOML 1.1 grammar; plain dict[str, list[str]], starting at <start>.

Specification: https://toml.io/en/v1.1.0
Syntax reference: https://github.com/toml-lang/toml/blob/1.1.0/toml.abnf

Document structure, keys, containers, numbers and strings use recursive rules,
not example documents. There are no grammar-imposed length/depth limits.

This grammar covers syntax. Duplicate keys, conflicting table definitions and
leap-second context still need semantic checking. Year 0000 / large numbers
may also exceed a parser's representation. Do not equate SUT acceptance with
specification validity.

For practical fuzzer performance, RAW non-ASCII text is limited to Latin-1
(U+0080..U+00FF). Escapes cover ALL Unicode scalar values in basic strings and
basic quoted keys. This is the one intentional character-alphabet restriction;
see <non-ascii> to lift it. This is not a complete generator of every TOML text.

Expand a derivation tree / tokenize productions before expansion. Rescanning
rendered output for <...> can mistake literal text for grammar nonterminals.
"""

from string import ascii_letters, digits, hexdigits


TOML_GRAMMAR = {
    "<start>": ["<document>"],

    # Headers and assignments are general statements, not named templates.
    # The final expression may end at EOF; empty expressions permit blank
    # lines, trailing newlines, comment-only files, and the empty document.
    "<document>": ["<expression><document-tail>"],
    "<document-tail>": ["", "<newline><expression><document-tail>"],
    "<expression>": [
        "<ws><optional-comment>",
        "<ws><keyval><ws><optional-comment>",
        "<ws><table-header><ws><optional-comment>",
    ],
    "<table-header>": ["[<ws><key><ws>]", "[[<ws><key><ws>]]"],
    "<keyval>": ["<key><ws>=<ws><value>"],
    "<key>": ["<simple-key><key-tail>"],
    "<key-tail>": ["", "<ws>.<ws><simple-key><key-tail>"],
    "<simple-key>": ["<bare-key>", "<basic-string>", "<literal-string>"],
    "<bare-key>": ["<bare-key-char><bare-key-tail>"],
    "<bare-key-tail>": ["", "<bare-key-char><bare-key-tail>"],
    "<bare-key-char>": list(ascii_letters + digits + "_-"),

    # Horizontal whitespace does not include newlines or other Unicode
    # spaces. Comments inside containers MUST terminate with a newline.
    "<ws>": ["", "<ws-char><ws>"],
    "<ws-char>": [" ", "\t"],
    "<newline>": ["\n", "\r\n"],
    "<optional-comment>": ["", "<comment>"],
    "<comment>": ["#<comment-text>"],
    "<comment-text>": ["", "<comment-char><comment-text>"],
    "<comment-char>": ["<comment-ascii>", "<non-ascii>"],
    "<comment-ascii>": ["\t"] + [chr(n) for n in range(0x20, 0x7F)],
    "<trivia>": [
        "", "<ws-char><trivia>", "<newline><trivia>",
        "<comment><newline><trivia>",
    ],

    "<value>": [
        "<string>", "<integer>", "<floating-point>", "<boolean>",
        "<date-time>", "<array>", "<inline-table>",
    ],
    "<boolean>": ["true", "false"],

    # Shared trivia admits any mixture of comments and blank lines before
    # values, commas and closing delimiters, including empty containers.
    # Only nonempty containers can have a trailing comma.
    "<array>": ["[<trivia><array-body>]"],
    "<array-body>": ["", "<value><trivia><array-tail>"],
    "<array-tail>": ["", ",<trivia><array-body>"],
    "<inline-table>": ["{<trivia><inline-body>}"],
    "<inline-body>": ["", "<keyval><trivia><inline-tail>"],
    "<inline-tail>": ["", ",<trivia><inline-body>"],

    # Quoted keys reuse ONLY the single-line string rules.
    "<string>": [
        "<basic-string>", "<literal-string>",
        "<multi-basic-string>", "<multi-literal-string>",
    ],
    "<basic-string>": ['"<basic-chars>"'],
    "<basic-chars>": ["", "<basic-char><basic-chars>"],
    "<basic-char>": ["<basic-ascii>", "<non-ascii>", "<escape>"],
    "<basic-ascii>": ["\t"] + [
        chr(n) for n in range(0x20, 0x7F) if n not in (0x22, 0x5C)
    ],
    "<literal-string>": ["'<literal-chars>'"],
    "<literal-chars>": ["", "<literal-char><literal-chars>"],
    "<literal-char>": ["<literal-ascii>", "<non-ascii>"],
    "<literal-ascii>": ["\t"] + [
        chr(n) for n in range(0x20, 0x7F) if n != 0x27
    ],

    # At most two unescaped delimiter quotes in a run. Requiring content
    # after an interior run prevents adjacent runs making an early close.
    # A final run of zero, one or two quotes handles 3/4/5-quote endings.
    "<multi-basic-string>": ['"""<ml-basic-body>"""'],
    "<ml-basic-body>": [
        "", "<ml-basic-content><ml-basic-body>", '<basic-quote-run>',
        "<basic-quote-run><ml-basic-content><ml-basic-body>",
    ],
    "<basic-quote-run>": ['"', '""'],
    "<ml-basic-content>": ["<basic-char>", "<newline>", "<continuation>"],
    "<continuation>": ["\\<ws><newline><continued-whitespace>"],
    "<continued-whitespace>": [
        "", "<ws-char><continued-whitespace>",
        "<newline><continued-whitespace>",
    ],
    "<multi-literal-string>": ["'''<ml-literal-body>'''"],
    "<ml-literal-body>": [
        "", "<ml-literal-content><ml-literal-body>", "<literal-quote-run>",
        "<literal-quote-run><ml-literal-content><ml-literal-body>",
    ],
    "<literal-quote-run>": ["'", "''"],
    "<ml-literal-content>": ["<literal-char>", "<newline>"],
    "<escape>": [
        "\\\\", '\\"', "\\b", "\\t", "\\n", "\\f", "\\r", "\\e",
        "\\x<hex><hex>", "\\u<scalar-4hex>", "\\U<scalar-8hex>",
    ],
    # 0000..D7FF, E000..FFFF, and 00010000..0010FFFF; no surrogates.
    "<scalar-4hex>": [
        "<hex-not-d><hex><hex><hex>", "<hex-d><hex-0-7><hex><hex>",
    ],
    "<scalar-8hex>": [
        "0000<scalar-4hex>", "000<hex-nonzero><hex><hex><hex><hex>",
        "0010<hex><hex><hex><hex>",
    ],
    "<hex-not-d>": list("0123456789abcefABCEF"),
    "<hex-d>": ["d", "D"],
    "<hex-0-7>": list("01234567"),
    "<hex-nonzero>": list("123456789abcdefABCDEF"),

    # Signs belong only to decimal integers. Separators must be between
    # digits; decimal integer parts cannot have a leading zero.
    "<integer>": [
        "<decimal-integer>", "0x<hex><hex-tail>",
        "0o<oct><oct-tail>", "0b<bit><bit-tail>",
    ],
    "<decimal-integer>": ["<sign><unsigned-decimal>"],
    "<unsigned-decimal>": ["0", "<nonzero><digit-tail>"],
    "<sign>": ["", "+", "-"],
    "<digit-tail>": ["", "<digit><digit-tail>", "_<digit><digit-tail>"],
    "<hex-tail>": ["", "<hex><hex-tail>", "_<hex><hex-tail>"],
    "<oct-tail>": ["", "<oct><oct-tail>", "_<oct><oct-tail>"],
    "<bit-tail>": ["", "<bit><bit-tail>", "_<bit><bit-tail>"],
    "<digit>": list(digits),
    "<nonzero>": list("123456789"),
    "<hex>": list(hexdigits),
    "<oct>": list("01234567"),
    "<bit>": ["0", "1"],
    "<floating-point>": [
        "<decimal-integer><exponent>",
        "<decimal-integer>.<digit><digit-tail><optional-exponent>",
        "<sign>inf", "<sign>nan",
    ],
    "<optional-exponent>": ["", "<exponent>"],
    "<exponent>": ["<exponent-letter><sign><digit><digit-tail>"],
    "<exponent-letter>": ["e", "E"],

    # No sample dates/times. These ranges follow the calendar/time rules.
    # Calendar dates are narrowed beyond the official ABNF's 2DIGIT fields.
    "<date-time>": [
        "<date>", "<time>", "<date><time-delimiter><time>",
        "<date><time-delimiter><time><offset>",
    ],
    "<date>": [
        "<year>-<month>-<day-01-28>",
        "<year>-<month-not-feb>-<day-29-30>",
        "<year>-<month-31>-31", "<leap-year>-02-29",
    ],
    "<year>": ["<digit><digit><digit><digit>"],
    "<leap-year>": [
        "<digit><digit><nonzero-multiple-of-four>",
        "<multiple-of-four>00",
    ],
    "<multiple-of-four>": [f"{n:02d}" for n in range(0, 100, 4)],
    "<nonzero-multiple-of-four>": [f"{n:02d}" for n in range(4, 100, 4)],
    "<month>": [f"{n:02d}" for n in range(1, 13)],
    "<month-not-feb>": [f"{n:02d}" for n in range(1, 13) if n != 2],
    "<month-31>": [f"{n:02d}" for n in range(1, 13) if n in (1, 3, 5, 7, 8, 10, 12)],
    "<day-01-28>": [f"{n:02d}" for n in range(1, 29)],
    "<day-29-30>": ["29", "30"],
    "<time>": ["<hour>:<minute><optional-seconds>"],
    "<optional-seconds>": ["", ":<second><optional-fraction>"],
    "<optional-fraction>": ["", ".<digit><fraction-tail>"],
    "<fraction-tail>": ["", "<digit><fraction-tail>"],
    "<hour>": [f"{n:02d}" for n in range(24)],
    "<minute>": [f"{n:02d}" for n in range(60)],
    # 60 is context-dependent (RFC 3339 leap seconds), not generally valid.
    "<second>": [f"{n:02d}" for n in range(61)],
    "<time-delimiter>": ["T", "t", " "],
    "<offset>": ["Z", "z", "+<hour>:<minute>", "-<hour>:<minute>"],
    # Compact RAW Unicode alphabet: U+0080..U+00FF. Unicode escapes above
    # still cover every scalar in basic strings and basic quoted keys.
    # For complete raw Unicode, replace the range with the two scalar ranges:
    # range(0x80, 0xD800) and range(0xE000, 0x110000). This costs ~100 MB
    # and over one million alternatives; keep the same alphabet in all runs.
    "<non-ascii>": [chr(n) for n in range(0x80, 0x100)],
}

GRAMMAR = TOML_GRAMMAR
