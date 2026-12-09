
from enum import Enum

import json5
import tomlkit

from fuzzingbook.Fuzzer import RandomFuzzer
from fuzzingbook.Grammars import trim_grammar

from fuzzer import (
    HeuristicFuzzer,
    ProductionFreq,
    SymbolFreq,
    Repetition,
    SubtreeReuse,
    Recursion,
    Coverage,
    Hybrid
)

from Grammar.json5_grammar import JSON5_GRAMMAR
from Grammar.toml_grammar import TOML_GRAMMAR

from toml_sort.tomlsort import (
    TomlSort,
    CommentConfiguration,
    SortConfiguration,
    FormattingConfiguration,
    SortOverrideConfiguration,
)

from json_repair import repair_json

def jsonrepair_sut(source):
    accepted = False

    for config in JSONREPAIR_CONFIGS:
        try:
            repair_json(
                source,
                return_objects=True,
                skip_json_loads=True,
                **config
            )
            accepted = True

        except ValueError:
            pass

    if not accepted:
        raise ValueError("Rejected by all JSONREPAIR configurations")

class SUT(Enum):
    JSON5 = "json5"
    TOML = "toml"
    TOMLSORT = "tomlsort"
    JSONREPAIR = "jsonrepair"

JSON5_CONFIGS = [
    {"strict": True, "consume_trailing": True},
    {"strict": False, "consume_trailing": False},
]

JSONREPAIR_CONFIGS = [
    {},
    {"stream_stable": True},
    {"strict": True},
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
        [
            "*/tomlkit/parser.py",
            "*/tomlkit/source.py",
            "*/tomlkit/_utils.py",
        ]
    ),
    SUT.TOMLSORT: (
        TOML_GRAMMAR,
        tomlsort_sut,
        "toml_sort",
        "*/toml_sort/tomlsort.py"
    ),
    SUT.JSONREPAIR: (
        JSON5_GRAMMAR,
        jsonrepair_sut,
        "json_repair",
        [
            "*/json_repair/json_parser.py",
            "*/json_repair/parse_array.py",
            "*/json_repair/parse_object.py",
            "*/json_repair/parse_string.py",
            "*/json_repair/parse_number.py",
            "*/json_repair/parse_comment.py",
            "*/json_repair/parser_parenthesized.py",
        ]
    ),
}


class Strategy(Enum):
    RANDOM = "random"
    BASELINE = "baseline"
    PRODUCTION_FREQ = "production_freq"
    SYMBOL_FREQ = "symbol_freq"
    REPETITION = "repetition"
    REUSE = "reuse"
    RECURSION = "recursion"
    COVERAGE = "coverage"
    HYBRID = "hybrid"
    
STRATEGY_CLASSES = {
    Strategy.RANDOM: RandomFuzzer,
    Strategy.BASELINE: HeuristicFuzzer,
    Strategy.PRODUCTION_FREQ: ProductionFreq,
    Strategy.SYMBOL_FREQ: SymbolFreq,
    Strategy.REPETITION: Repetition,
    Strategy.REUSE: SubtreeReuse,
    Strategy.RECURSION: Recursion,
    Strategy.COVERAGE: Coverage,
    Strategy.HYBRID: Hybrid
}


# Experiment settings
DEFAULT_SUT = SUT.JSON5
DEFAULT_STRATEGY = Strategy.BASELINE
MAX_TESTS = 8000

# Generation settings
MAX_NONTERMINALS = 100
MAX_STEPS = 200

# Mutation settings
MUTATION_RATE = 0.30
TREE_MUTATION_RATE = 0.25
MAX_MUTATIONS = 5


# Initialize the selected fuzzer
def create_generator(strategy, grammar):
    generator_class = STRATEGY_CLASSES[strategy]

    if issubclass(generator_class, HeuristicFuzzer):
        return generator_class(
            trim_grammar(grammar),
            start_symbol="<start>",
            max_nonterminals=MAX_NONTERMINALS,
            max_steps=MAX_STEPS
        )

    return generator_class()