
from enum import Enum

import json5
import tomlkit

from fuzzingbook.GrammarFuzzer import GrammarFuzzer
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
from ruamel.yaml import YAML


class SUT(Enum):
    JSON5 = "json5"
    TOML = "toml"
    TOMLSORT = "tomlsort"
    YAML = "yaml"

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

YAML_CONFIGS = [
    {},
    {"default_flow_style": True, "width": 20},
    {"default_flow_style": False},
    {"canonical": True},
    {"default_style": "'", "width": 20},
    {"default_style": '"', "allow_unicode": False, "width": 20},
    {"default_style": "|", "default_flow_style": False},
    {"default_style": ">", "default_flow_style": False, "width": 20},
    {"version": (1, 2), "explicit_start": True, "explicit_end": True, "line_break": "\r\n"},
    {"version": (1, 1)},
    {"tags": {"!e!": "tag:example.org,2026:"}},
    # A binary stream is necessary to exercise the emitter's encoding paths.
    {"encoding": "utf-16-le", "allow_unicode": False, "width": 20},
]


def yaml_sut(source):
    data = json5.loads(source)
    first_output = None
    for config in YAML_CONFIGS:
        # A fresh instance also prevents a failed dump contaminating later tests.
        yaml = YAML(typ="safe", pure=True)
        for attribute, value in config.items():
            setattr(yaml, attribute, value)
        output = BytesIO() if "encoding" in config else StringIO()
        yaml.dump(data, output)
        if first_output is None:
            first_output = output.getvalue()
    return first_output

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
    SUT.YAML: (
    JSON5_GRAMMAR,
    yaml_sut,
    "ruamel.yaml",
    "*/ruamel/yaml/emitter.py"
    ),
}


class Strategy(Enum):
    RANDOM = "random"
    BASELINE = "baseline"
    HEURISTICFREQSIMPLE = "heuristic frequency simple",
    HEURISTICFREQCOMPLEX = "heuristic frequency complex",
    HEURISTICCOVERAGE = "heuristic coverage"


STRATEGY_CLASSES = {
    Strategy.RANDOM: RandomFuzzer,
    Strategy.BASELINE: GrammarFuzzer,
    Strategy.HEURISTICFREQSIMPLE: HeuristicGrammarFuzzerSymbolFreq,
    Strategy.HEURISTICFREQCOMPLEX: HeuristicGrammarFuzzerProductionFreq,
    Strategy.HEURISTICCOVERAGE: HeuristicGrammarFuzzerCoverage
}


DEFAULT_SUT = SUT.JSON5
DEFAULT_STRATEGY = Strategy.BASELINE
MAX_TESTS = 1000
MAX_NONTERMINALS = 30
MUTATION_RATE = 0.30
MAX_MUTATIONS = 3