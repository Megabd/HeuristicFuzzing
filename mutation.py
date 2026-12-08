import random
from copy import deepcopy
from fuzzingbook.GrammarFuzzer import all_terminals
from fuzzingbook.MutationFuzzer import mutate


def mutate_input(
    generated,
    tree=None,
    mutation_rate=0.3,
    tree_mutation_rate=0.25,
    max_mutations=3
):
    original = generated

    if random.random() < mutation_rate:

        if tree is not None and random.random() < tree_mutation_rate:
            generated = all_terminals(mutate_tree(tree))

        else:
            for _ in range(random.randint(1, max_mutations)):
                generated = mutate(generated)

    return generated, generated != original



def collect_mutation_targets(tree):
    symbol, children = tree
    targets = []

    for index, child in enumerate(children or []):
        if all_terminals(child):
            targets.append((children, index))

        targets.extend(collect_mutation_targets(child))

    return targets


def mutate_tree(tree):
    tree = deepcopy(tree)
    targets = collect_mutation_targets(tree)

    if not targets:
        return tree

    children, index = random.choice(targets)

    operation = random.choice([
        "delete",
        "duplicate"
    ])

    if operation == "delete":
        children[index] = ("", [])

    elif operation == "duplicate":
        children.insert(
            index,
            deepcopy(children[index])
        )

    return tree