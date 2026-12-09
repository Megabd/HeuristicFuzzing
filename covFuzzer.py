from collections import defaultdict

from fuzzingbook.GrammarFuzzer import Callable, DerivationTree, GrammarFuzzer, Optional, all_terminals, nonterminals

from fuzzingbook.Grammars import trim_grammar
from Grammar.json5_grammar import JSON5_GRAMMAR
from Grammar.toml_grammar import TOML_GRAMMAR
import inspect
import random
from collections import defaultdict
import json
from fuzzingbook.GrammarFuzzer import tree_to_string


class HeuristicGrammarFuzzerCoverage(GrammarFuzzer):
    def __init__(
        self,
        grammar,
        *args,
        selection="weighted",
        reward_factor=1.2,
        success_penalty=0.9,
        failure_penalty=0.8,
        min_weight=0.01,
        max_weight=100.0,
        coverage=0,
        **kwargs
    ):
        super().__init__(grammar, *args, **kwargs)

        # Initialize all production weights equally
        self.production_weights = {}

        for nonterminal, productions in grammar.items():
            for production in productions:
                self.production_weights[
                    (nonterminal, production)
                ] = 1.0

        self.selection = selection

        # Weight adjustment parameters
        self.reward_factor = reward_factor
        self.success_penalty = success_penalty
        self.failure_penalty = failure_penalty

        self.min_weight = min_weight
        self.max_weight = max_weight

        self.coverage = coverage

        # Productions used in the most recently generated tree
        self.lastTreeProductions = []

    # --------------------------------------------------
    # Production tracking
    # --------------------------------------------------

    def track_production(self, symbol, expansion):

        self.lastTreeProductions.append(
            (symbol, expansion)
        )

    # --------------------------------------------------
    # Weight adjustment
    # --------------------------------------------------

    def adjust_production_weights(self, coveragePercent):

        used_productions = set(self.lastTreeProductions)

        if coveragePercent > self.coverage:

            # Reward productions used in the successful tree
            for production in self.production_weights:

                if production in used_productions:
                    self.production_weights[production] *= (
                        self.reward_factor
                    )
                
                else:
                    self.production_weights[production] *= (
                        self.success_penalty
                    )
                
            self.coverage = coveragePercent

        else:

            # Penalize productions used in unsuccessful trees
            for production in used_productions:

                self.production_weights[production] *= (
                    self.failure_penalty
                )
            
        # Keep weights within reasonable boundaries
        for production in self.production_weights:

            self.production_weights[production] = max(
                self.min_weight,
                min(
                    self.max_weight,
                    self.production_weights[production]
                )
            )

    # --------------------------------------------------
    # Production selection
    # --------------------------------------------------

    def select_heuristic_expansion(self, symbol, expansions):

        weights = [
            self.production_weights[(symbol, expansion)]
            for expansion in expansions
        ]

        if self.selection == "random":

            return random.randrange(len(expansions))

        elif self.selection == "max":

            best_weight = max(weights)

            selected_indices = [
                i for i, weight in enumerate(weights)
                if weight == best_weight
            ]

            return random.choice(selected_indices)

        elif self.selection == "weighted":

            return random.choices(
                range(len(expansions)),
                weights=weights,
                k=1
            )[0]

        else:
            raise ValueError(
                f"Unknown selection strategy: {self.selection}"
            )

    # --------------------------------------------------
    # Heuristic expansion
    # --------------------------------------------------

    def expand_node_by_heuristic(self, node):

        symbol, children = node
        assert children is None

        expansions = self.grammar[symbol]

        index = self.select_heuristic_expansion(
            symbol, expansions
        )

        chosen_expansion = expansions[index]

        self.track_production(
            symbol, chosen_expansion
        )

        chosen_children = self.expansion_to_children(
            chosen_expansion
        )

        chosen_children = self.process_chosen_children(
            chosen_children, chosen_expansion
        )

        return (symbol, chosen_children)

    # --------------------------------------------------
    # Cost-based expansion override
    # --------------------------------------------------

    def expand_node_by_cost(
        self,
        node: DerivationTree,
        choose: Callable = min
    ) -> DerivationTree:

        symbol, children = node
        assert children is None

        expansions = self.grammar[symbol]

        children_alternatives_with_cost = [
            (
                self.expansion_to_children(expansion),
                self.expansion_cost(expansion, {symbol}),
                expansion
            )
            for expansion in expansions
        ]

        costs = [
            cost for child, cost, expansion
            in children_alternatives_with_cost
        ]

        chosen_cost = choose(costs)

        children_with_chosen_cost = [
            child for child, child_cost, _
            in children_alternatives_with_cost
            if child_cost == chosen_cost
        ]

        expansion_with_chosen_cost = [
            expansion for _, child_cost, expansion
            in children_alternatives_with_cost
            if child_cost == chosen_cost
        ]

        index = self.choose_node_expansion(
            node, children_with_chosen_cost
        )

        chosen_children = children_with_chosen_cost[index]
        chosen_expansion = expansion_with_chosen_cost[index]

        self.track_production(
            symbol, chosen_expansion
        )

        chosen_children = self.process_chosen_children(
            chosen_children, chosen_expansion
        )

        return (symbol, chosen_children)

    # --------------------------------------------------
    # Tree expansion
    # --------------------------------------------------

    def expand_tree(self, tree):

        # Reset tracking for the new tree
        self.lastTreeProductions = []

        self.log_tree(tree)

        tree = self.expand_tree_with_strategy(
            tree,
            self.expand_node_max_cost,
            self.min_nonterminals
        )

        tree = self.expand_tree_with_strategy(
            tree,
            self.expand_node_by_heuristic,
            self.max_nonterminals,
            max_steps=200
        )

        tree = self.expand_tree_with_strategy(
            tree,
            self.expand_node_min_cost
        )

        assert self.possible_expansions(tree) == 0

        return tree

    def expand_tree_with_strategy(
        self,
        tree: DerivationTree,
        expand_node_method: Callable,
        limit: Optional[int] = None,
        max_steps: Optional[int] = None
    ):

        self.expand_node = expand_node_method

        steps = 0

        while (
            (limit is None or self.possible_expansions(tree) < limit)
            and self.any_possible_expansions(tree)
            and (max_steps is None or steps < max_steps)
        ):
            tree = self.expand_tree_once(tree)
            self.log_tree(tree)
            steps += 1

        return tree

    # --------------------------------------------------
    # Coverage-based feedback
    # --------------------------------------------------

    def fuzz(self, coveragePercent):

        if self.coverage > 65:
            if self.lastTreeProductions:
                self.adjust_production_weights(coveragePercent)

        return super().fuzz()

    # --------------------------------------------------
    # Statistics
    # --------------------------------------------------

    def get_production_statistics(self):
        return dict(self.production_weights)

    def reset_production_weights(self):

        for production in self.production_weights:
            self.production_weights[production] = 1.0

        self.coverage = 0

