
from enum import Enum

import json5
import tomlkit

from fuzzingbook.GrammarFuzzer import GrammarFuzzer
from fuzzer import (
    HeuristicGrammarFuzzerFrequency,
    HeuristicGrammarFuzzerRepetition,
    HeuristicGrammarFuzzerSubtreeReuse,
    HeuristicGrammarFuzzerDepth,
)
from fregProductFuzzer import HeuristicGrammarFuzzerProductionFreq
from fregSymbolFuzzer import HeuristicGrammarFuzzerSymbolFreq
from covFuzzer import HeuristicGrammarFuzzerCoverage

from fuzzingbook.Fuzzer import RandomFuzzer
from Grammar.json5_grammar import JSON5_GRAMMAR
from Grammar.toml_grammar import TOML_GRAMMAR
from toml_sort.tomlsort import (
    TomlSort,
    CommentConfiguration,
    SortConfiguration,
    FormattingConfiguration,
    SortOverrideConfiguration,
)
from io import BytesIO, StringIO
from fuzzingbook.Grammars import trim_grammar

class SUT(Enum):
    JSON5 = "json5"
    TOML = "toml"
    TOMLSORT = "tomlsort"

JSON5_CONFIGS = [
    {"strict": True, "consume_trailing": True},
    {"strict": False, "consume_trailing": False},
]

TOMLSORT_CONFIGS = [
    # 1. Default behavior
    {},

    # 2. Enable optional sorting and formatting
    {
        "sort_config": SortConfiguration(
            tables=True,
            table_keys=True,
            inline_tables=True,
            inline_arrays=True,
            ignore_case=True,
            first=["beta", "alpha"],
        ),
        "format_config": FormattingConfiguration(
            spaces_before_inline_comment=1,
            spaces_indent_inline_array=4,
            trailing_comma_inline_array=True,
        ),
        "sort_config_overrides": {
            # Exact path override
            "alpha": SortOverrideConfiguration(
                table_keys=False,
                inline_tables=True,
                inline_arrays=True,
                first=["b", "a"],
            ),
            # Wildcard path override
            "*": SortOverrideConfiguration(
                inline_tables=True,
                inline_arrays=True,
            ),
        },
    },

    # 3. Remove comments and disable sorting options
    {
        "comment_config": CommentConfiguration(
            header=False,
            footer=False,
            inline=False,
            block=False,
        ),
        "sort_config": SortConfiguration(
            tables=False,
            table_keys=False,
            inline_tables=False,
            inline_arrays=False,
        ),
    },
]

def json5_sut(source):
    accepted = False

    for config in JSON5_CONFIGS:
        try:
            json5.loads(source, **config)
            accepted = True
        except ValueError:
            pass

    if not accepted:
        raise ValueError("Rejected by all JSON5 configurations")


def tomlsort_sut(source):
    first_output = None

    for config in TOMLSORT_CONFIGS:
        try:
            output = TomlSort(source, **config).sorted()

            if first_output is None:
                first_output = output

        except ValueError:
            pass

    if first_output is None:
        raise ValueError("Rejected by all TOMLSORT configurations")

    return first_output

SUT_CONFIG = {
    SUT.JSON5: (
        JSON5_GRAMMAR,
        json5_sut,
        "json5",
        "*/json5/parser.py"
    ),
    SUT.TOML: (
    TOML_GRAMMAR,
    tomlkit.loads,
    "tomlkit",
    "*/tomlkit/parser.py"
    ),
    SUT.TOMLSORT: (
    TOML_GRAMMAR,
    tomlsort_sut,
    "toml_sort",
    "*/toml_sort/tomlsort.py"),
}


class Strategy(Enum):
    RANDOM = "random"
    BASELINE = "baseline"
    REPEAT = "repeat"
    REUSE = "reuse"
    RECUR = "recur"
    HEURISTICFREQSIMPLE = "heuristic frequency simple",
    HEURISTICFREQCOMPLEX = "heuristic frequency complex",
    HEURISTICCOVERAGE = "heuristic coverage"
    


STRATEGY_CLASSES = {
    Strategy.RANDOM: RandomFuzzer,
    Strategy.BASELINE: GrammarFuzzer,
    Strategy.HEURISTIC: HeuristicGrammarFuzzerFrequency,
    Strategy.REPEAT: HeuristicGrammarFuzzerRepetition,
    Strategy.REUSE: HeuristicGrammarFuzzerSubtreeReuse,
    Strategy.RECUR: HeuristicGrammarFuzzerDepth,
    Strategy.HEURISTICFREQSIMPLE: HeuristicGrammarFuzzerSymbolFreq,
    Strategy.HEURISTICFREQCOMPLEX: HeuristicGrammarFuzzerProductionFreq,
    Strategy.HEURISTICCOVERAGE: HeuristicGrammarFuzzerCoverage
}


DEFAULT_SUT = SUT.JSON5
DEFAULT_STRATEGY = Strategy.BASELINE
MAX_TESTS = 5000
MAX_NONTERMINALS = 100
MUTATION_RATE = 0.30
TREE_MUTATION_RATE = 0.25
MAX_MUTATIONS = 3


# If it is not a grammar based fuzzer, return it, otherwise, constructor stuff
def create_generator(strategy, grammar):
    generator_class = STRATEGY_CLASSES[strategy]

    if issubclass(generator_class, GrammarFuzzer):
        return generator_class(
            trim_grammar(grammar),
            start_symbol="<start>",
            max_nonterminals=MAX_NONTERMINALS
        )

    return generator_class()