import math
import random
from collections import defaultdict
from copy import deepcopy
from typing import Callable, Optional

from fuzzingbook.GrammarFuzzer import (
    DerivationTree,
    GrammarFuzzer,
    all_terminals,
)
from fuzzingbook.Grammars import exp_string, nonterminals


class HeuristicFuzzer(GrammarFuzzer):
    """Shared generation algorithm; uniform selection by default. Our base class"""
    # Does it need coverage feedback?
    requires_coverage = False
    # Minimum additive weight for weighted selection.
    weight_floor = 0.0

    def __init__(self, grammar, *args, selection="random", max_steps=200, **kwargs):
        super().__init__(grammar, *args, **kwargs)
        if selection not in {"random", "max", "weighted"}:
            raise ValueError(f"Unknown selection strategy: {selection}")
        
        # Selection is how we select production (based on some score or random). 
        # Max_steps is max number of expandsions during middle phase.
        # Production count is keeping track of how many times a production has been used across inputs.
        # lastTreeProductions is the production used in the last input
        self.selection = selection
        self.max_steps = max_steps
        self.production_counts = defaultdict(int)
        self.reset_production_counts()
        self.lastTreeProductions = []

    # Production tracking
    # Symbol is the nonterminal being expanded.
    # Combine symbol and expansion into a key.
    @staticmethod
    def production_key(symbol, expansion):
        return symbol, exp_string(expansion)

    # Uses above as key. Can be overridden.
    def count_key(self, symbol, expansion):
        return self.production_key(symbol, expansion)

    # Add production to lastTreeProductions, and update count.
    def track_production(self, symbol, expansion):
        self.lastTreeProductions.append(self.production_key(symbol, expansion))
        self.update_production_count(symbol, expansion)
    
    # Update count of production using count key. Again subclass can override count key to decide how to group productions
    def update_production_count(self, symbol, expansion):
        self.production_counts[self.count_key(symbol, expansion)] += 1

    # Return the counts as a copied dictionary. 
    def get_production_statistics(self):
        return dict(self.production_counts)

    # Reset all production counters to zero. We add all possible productions with count = 0
    def reset_production_counts(self):
        self.production_counts.clear()
        for symbol, expansions in self.grammar.items():
            for expansion in expansions:
                self.production_counts[self.count_key(symbol, expansion)] = 0

    # Production selection
    # What is the score of each possible expansion? Baseline, all just have score of 1.
    # Override this, not below.
    def expansion_scores(self, symbol, expansions):
        return [1.0] * len(expansions)

    # This is how we select the expansion. Random = all have same chance. 
    # Max = highest score is always chosen
    # Otherwise, weighted. Choose randomly, chance based on scores.
    # Return index of expansion
    def select_heuristic_expansion(self, symbol, expansions):
        if self.selection == "random":
            return random.randrange(len(expansions))

        scores = self.expansion_scores(symbol, expansions)

        if self.selection == "max":
            best = max(scores)
            return random.choice([i for i, score in enumerate(scores) if score == best])

        weights = [max(0.0, score) + self.weight_floor for score in scores]
        if not any(weights):
            return random.randrange(len(expansions))
        return random.choices(range(len(expansions)), weights=weights, k=1)[0]

    # Node expansion

    # Track and finalize the selected expansion
    def finish_expansion(self, symbol, expansion, children):
        self.track_production(symbol, expansion)
        children = self.process_chosen_children(children, expansion)
        return symbol, children

    # Expand a node using the current heuristic
    def expand_node_by_heuristic(self, node):
        symbol, children = node
        assert children is None

        expansions = self.grammar[symbol]
        index = self.select_heuristic_expansion(symbol, expansions)
        expansion = expansions[index]
        return self.finish_expansion(symbol, expansion, self.expansion_to_children(expansion))

    # Expand using minimum or maximum production cost. Fuzzing book.
    def expand_node_by_cost(self, node: DerivationTree, choose: Callable = min):
        symbol, children = node
        assert children is None

        alternatives = [
            (self.expansion_to_children(expansion),
             self.expansion_cost(expansion, {symbol}), expansion)
            for expansion in self.grammar[symbol]
        ]
        chosen_cost = choose([cost for _, cost, _ in alternatives])
        candidates = [(children, expansion) for children, cost, expansion in alternatives
                      if cost == chosen_cost]
        index = self.choose_node_expansion(node, [children for children, _ in candidates])
        children, expansion = candidates[index]
        return self.finish_expansion(symbol, expansion, children)

    # Tree expansion

    # Reset
    def reset_input_state(self):
        self.lastTreeProductions.clear()

    # The core, controls the entire generation. 3 phases like in fuzzing book.
    def expand_tree(self, tree):
        self.reset_input_state()
        self.log_tree(tree)
        # Grow the initial tree
        tree = self.expand_tree_with_strategy(tree, self.expand_node_max_cost,
                                              self.min_nonterminals)
        # Explore using the current heuristic
        tree = self.expand_tree_with_strategy(tree, self.expand_node_by_heuristic,
                                              self.max_nonterminals, self.max_steps)
        # Complete remaining unexpanded nodes
        tree = self.expand_tree_with_strategy(tree, self.expand_node_min_cost)
        assert self.possible_expansions(tree) == 0
        return tree


    def expand_tree_with_strategy(self, tree: DerivationTree,
                                  expand_node_method: Callable,
                                  limit: Optional[int] = None,
                                  max_steps: Optional[int] = None):
        self.expand_node = expand_node_method
        steps = 0

        while ((limit is None or self.possible_expansions(tree) < limit)
               and self.any_possible_expansions(tree)
               and (max_steps is None or steps < max_steps)):
            tree = self.expand_tree_once(tree)
            self.log_tree(tree)
            steps += 1
        return tree

    # Override if coverage is used.
    def update_coverage(self, pct):
        pass


# Favor production that have been used less.
class ProductionFreq(HeuristicFuzzer):
    weight_floor = 0.01

    def __init__(self, grammar, *args, selection="weighted",
                 frequency_function="inverse", normalize_frequency=True,
                 frequency_alpha=0.1, **kwargs):
        super().__init__(grammar, *args, selection=selection, **kwargs)
        self.frequency_function = frequency_function
        self.normalize_frequency = normalize_frequency
        self.frequency_alpha = frequency_alpha

    # The different functions for score
    def expansion_frequency_cost(self, symbol, expansion):
        count = self.production_counts[self.count_key(symbol, expansion)]
        if self.frequency_function == "inverse":
            return 1 / (1 + count)
        if self.frequency_function == "sqrt":
            return 1 / math.sqrt(1 + count)
        if self.frequency_function == "exponential":
            return math.exp(-self.frequency_alpha * count)
        if self.frequency_function == "logarithmic":
            return -math.log1p(count)
        raise ValueError(f"Unknown frequency function: {self.frequency_function}")

    # The score override. Looks at all possible expansions, scores based on how many previous.
    def expansion_scores(self, symbol, expansions):
        scores = [self.expansion_frequency_cost(symbol, e) for e in expansions]
        if self.normalize_frequency:
            minimum, maximum = min(scores), max(scores)
            if maximum != minimum:
                scores = [(score - minimum) / (maximum - minimum) for score in scores]
            else:
                scores = [1.0] * len(scores)
        return scores

# Same as above, but only care about the expansion (not parent).
class SymbolFreq(ProductionFreq):

    def count_key(self, symbol, expansion):
        return exp_string(expansion)

# Chance to repeat the previous production for the same nonterminal.
# Otherwise, same as baseline.
class Repetition(HeuristicFuzzer):
    def __init__(self, grammar, *args, repetition_probability=0.6, **kwargs):
        super().__init__(grammar, *args, **kwargs)
        if not 0 <= repetition_probability <= 1:
            raise ValueError("Repetition probability must be between 0 and 1")
        self.repetition_probability = repetition_probability
        self.previous_productions = {}

    def select_heuristic_expansion(self, symbol, expansions):
        previous = self.previous_productions.get(symbol)
        if previous is not None and random.random() < self.repetition_probability:
            index = previous
        else:
            index = random.randrange(len(expansions))
        self.previous_productions[symbol] = index
        return index

    def reset_input_state(self):
        super().reset_input_state()
        self.previous_productions.clear()

# Gives productions a weight of 8 of they are recursive, 1 otherwise.
class Recursion(HeuristicFuzzer):
    def __init__(self, grammar, *args, recursive_weight=8.0,
                 selection="weighted", **kwargs):
        super().__init__(grammar, *args, selection=selection, **kwargs)
        if recursive_weight < 1:
            raise ValueError("Recursive weight must be at least 1")
        self.recursive_weight = recursive_weight
        # Map each nonterminal to the nonterminals it can expand into.
        self.dependencies = {
            symbol: {child for production in productions for child in nonterminals(production)}
            for symbol, productions in self.grammar.items()
        }
        self.depth_weights = {
            self.production_key(symbol, production): (
                self.recursive_weight if self.is_recursive(symbol, production) else 1.0
            )
            for symbol, productions in self.grammar.items()
            for production in productions
        }

    # Check if a production can eventually lead back to its own nonterminal.
    def is_recursive(self, symbol, production):
        visited = set()
        remaining = list(nonterminals(production))
        while remaining:
            current = remaining.pop()
            if current == symbol:
                return True
            if current in visited:
                continue
            visited.add(current)
            remaining.extend(self.dependencies.get(current, set()))
        return False

    def expansion_scores(self, symbol, expansions):
        return [self.depth_weights[self.production_key(symbol, e)] for e in expansions]

# Chance to reuse entire subtrees.
class SubtreeReuse(HeuristicFuzzer):
    def __init__(self, grammar, *args, reuse_probability=0.3,
                 max_subtree_nodes=100, **kwargs):
        super().__init__(grammar, *args, **kwargs)
        if not 0 <= reuse_probability <= 1:
            raise ValueError("Reuse probability must be between 0 and 1")
        self.reuse_probability = reuse_probability
        self.max_subtree_nodes = max_subtree_nodes
        self.completed_subtrees = defaultdict(list)
        self.reused_subtrees = 0

    # Save complete subtrees
    def expand_tree_once(self, tree):
        tree = super().expand_tree_once(tree)
        symbol, _ = tree
        if (symbol in self.grammar and not self.any_possible_expansions(tree)
                and 3 <= self.subtree_size(tree) <= self.max_subtree_nodes
                and all_terminals(tree).strip()):
            self.completed_subtrees[symbol].append(tree)
        return tree

    def subtree_size(self, tree):
        _, children = tree
        return 1 + sum(self.subtree_size(child) for child in (children or []))

    # If the subtree could be use, there is a chance we do.
    def expand_node_by_heuristic(self, node):
        symbol, _ = node
        candidates = self.completed_subtrees[symbol]
        if candidates and random.random() < self.reuse_probability:
            subtree = deepcopy(random.choice(candidates))
            self.reused_subtrees += 1
            self.count_subtree_productions(subtree)
            return subtree
        return super().expand_node_by_heuristic(node)

    # We bypass normal expansion, so use this to keep count.
    def count_subtree_productions(self, tree):
        symbol, children = tree
        if symbol in self.grammar and children is not None:
            expansion = "".join(child[0] for child in children)
            self.track_production(symbol, expansion)
            for child in children:
                self.count_subtree_productions(child)

    def reset_input_state(self):
        super().reset_input_state()
        self.completed_subtrees.clear()


class Coverage(HeuristicFuzzer):
    requires_coverage = True

    def __init__(self, grammar, *args, selection="weighted", reward_factor=1.5,
                 success_penalty=0.7, failure_penalty=0.7, min_weight=0.01,
                 max_weight=100.0, coverage=0, **kwargs):
        super().__init__(grammar, *args, selection=selection, **kwargs)
        if not 0 < min_weight <= 1.0 <= max_weight:
            raise ValueError("Weight bounds must contain 1.0 and be positive")
        self.reward_factor = reward_factor
        self.success_penalty = success_penalty  # Retained for compatibility; unused.
        self.failure_penalty = failure_penalty
        self.min_weight = min_weight
        self.max_weight = max_weight
        self.coverage = coverage
        self.production_weights = {key: 1.0 for key in self.production_counts}
        self._feedback_pending = False

    def expansion_scores(self, symbol, expansions):
        return [self.production_weights[self.production_key(symbol, e)] for e in expansions]

    def expand_tree(self, tree):
        tree = super().expand_tree(tree)
        self._feedback_pending = True
        return tree

    def update_coverage(self, pct):
        # An initial call sets the pre-existing coverage baseline.
        if self._feedback_pending:
            self.adjust_production_weights(pct)
            self._feedback_pending = False
        self.coverage = max(self.coverage, pct)

    def adjust_production_weights(self, coveragePercent):
        factor = (self.reward_factor if coveragePercent > self.coverage
                  else self.failure_penalty)
        for production in set(self.lastTreeProductions):
            self.production_weights[production] = max(
                self.min_weight,
                min(self.max_weight, self.production_weights[production] * factor)
            )
        self.coverage = max(self.coverage, coveragePercent)

    def get_production_statistics(self):
        return dict(self.production_weights)

    def reset_production_weights(self):
        for production in self.production_weights:
            self.production_weights[production] = 1.0
        self.coverage = 0
        self._feedback_pending = False

class Hybrid(HeuristicFuzzer):
    requires_coverage = True

    def __init__(
        self,
        grammar,
        *args,
        stagnation_limit=150,
        **kwargs
    ):
        super().__init__(grammar, *args, **kwargs)

        self.heuristics = [
            ProductionFreq(grammar, *args, **kwargs),
            SymbolFreq(grammar, *args, **kwargs),
            Recursion(grammar, *args, **kwargs),
            Repetition(grammar, *args, **kwargs)
        ]

        self.current_index = 0
        self.stagnation_limit = stagnation_limit
        self.stagnation_count = 0
        self.coverage = None

    # Use the currently active heuristic
    def select_heuristic_expansion(self, symbol, expansions):
        return self.heuristics[
            self.current_index
        ].select_heuristic_expansion(symbol, expansions)

    # Keep production counts updated for all heuristics
    def track_production(self, symbol, expansion):
        super().track_production(symbol, expansion)

        for heuristic in self.heuristics:
            heuristic.update_production_count(symbol, expansion)

    # Reset input-specific state
    def reset_input_state(self):
        super().reset_input_state()

        for heuristic in self.heuristics:
            heuristic.reset_input_state()

    # Check whether coverage has stagnated
    def update_coverage(self, pct):
        if self.coverage is None or pct > self.coverage:
            self.coverage = pct
            self.stagnation_count = 0
        else:
            self.stagnation_count += 1

        if self.stagnation_count >= self.stagnation_limit:
            self.switch_heuristic()

    # Cycle to the next heuristic
    def switch_heuristic(self):
        self.current_index = (
            self.current_index + 1
        ) % len(self.heuristics)

        self.stagnation_count = 0