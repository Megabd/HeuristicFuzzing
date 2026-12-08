import io
import coverage
import csv
import time
import argparse
from pathlib import Path
from datetime import datetime

# Capture coverage of SUT initialization
import_cov = coverage.Coverage(
    source=["json5", "tomlkit", "toml_sort"],
    branch=True,
    data_file=None
)

import_cov.start()

from config import (
    SUT,
    SUT_CONFIG,
    Strategy,
    DEFAULT_SUT,
    DEFAULT_STRATEGY,
    MAX_TESTS,
    MUTATION_RATE,
    MAX_MUTATIONS,
    TREE_MUTATION_RATE,
    create_generator
)

import_cov.stop()

from mutation import mutate_input


def run_experiment(sut, strategy):
    grammar, parser, _, parser_file = SUT_CONFIG[sut]

    parser_files = (
        parser_file if isinstance(parser_file, list)
        else [parser_file]
    )

    generator = create_generator(strategy, grammar)
    requires_coverage = getattr(generator, "requires_coverage", False)

    # Coverage checkpoints
    checkpoints = {1, 5, 10, 25, 50, 100, MAX_TESTS}
    checkpoints.update(range(200, MAX_TESTS + 1, 100))

    # Include initialization coverage
    cov = coverage.Coverage(
        include=parser_files,
        branch=True,
        data_file=None
    )
    cov.get_data().update(import_cov.get_data())

    # Initialize coverage feedback
    if requires_coverage:
        generator.update_coverage(
            cov.report(include=parser_files, file=io.StringIO())
        )

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    results = []
    accepted = rejected = crashes = 0
    total_time = 0.0
    mutated_count = 0
    fuzz_lengths = []

    for i in range(1, MAX_TESTS + 1):
        start_time = time.perf_counter()

        # Generate input
        generated = generator.fuzz()
        tree = getattr(generator, "derivation_tree", None)

        # Mutate input
        generated, mutated = mutate_input(
            generated,
            tree,
            mutation_rate=MUTATION_RATE,
            tree_mutation_rate=TREE_MUTATION_RATE,
            max_mutations=MAX_MUTATIONS
        )

        mutated_count += int(mutated)
        fuzz_lengths.append(len(generated))

        # Execute input and measure coverage
        cov.start()

        try:
            parser(generated)
            accepted += 1

        except ValueError:
            rejected += 1

        except Exception:
            crashes += 1

        finally:
            cov.stop()

        # Calculate coverage when needed
        if requires_coverage or i in checkpoints:
            pct = cov.report(
                include=parser_files,
                file=io.StringIO()
            )

        # Provide coverage feedback
        if requires_coverage:
            generator.update_coverage(pct)

        total_time += time.perf_counter() - start_time

        # Record results at checkpoints
        if i in checkpoints:
            results.append({
                "run_id": run_id,
                "parser": sut.value,
                "strategy": strategy.value,
                "inputs": i,
                "coverage_pct": round(pct, 2),
                "elapsed_seconds": round(total_time, 4),
                "accepted": accepted,
                "rejected": rejected,
                "crashes": crashes,
                "mutated": mutated_count,
                "fuzzLength": fuzz_lengths.copy()
            })

            fuzz_lengths.clear()

    # Export results
    output_dir = Path("results")
    output_dir.mkdir(exist_ok=True)

    filename = output_dir / f"{run_id}_{sut.value}_{strategy.value}.csv"

    with filename.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)

    # Print experiment summary
    print(f"{sut.value} / {strategy.value}:")
    print(f"  Coverage: {pct:.2f}% | Time: {total_time:.3f}s")
    print(f"  Accepted: {accepted} | Rejected: {rejected} | Crashes: {crashes}")
    print(f"  Mutated: {mutated_count}")
    print(f"  Saved: {filename}\n")

    # Export coverage reports
    cov.html_report(
        directory=str(
            output_dir / f"{run_id}_{sut.value}_{strategy.value}_html"
        ),
        include=parser_files,
        show_contexts=False
    )

    cov.json_report(
        include=parser_files,
        outfile=str(
            output_dir / f"{run_id}_{sut.value}_{strategy.value}_coverage.json"
        ),
        pretty_print=True
    )


# Command-line arguments
if __name__ == "__main__":
    cli = argparse.ArgumentParser()

    cli.add_argument(
        "sut",
        nargs="?",
        type=str.lower,
        choices=[s.value for s in SUT] + ["all"],
        default=DEFAULT_SUT.value
    )

    cli.add_argument(
        "strategy",
        nargs="?",
        type=str.lower,
        choices=[s.value for s in Strategy] + ["all"],
        default=None
    )

    args = cli.parse_args()

    # Select parsers
    suts = list(SUT) if args.sut == "all" else [SUT(args.sut)]

    # Select strategies
    if args.strategy == "all" or (args.sut == "all" and args.strategy is None):
        strategies = list(Strategy)
    else:
        strategies = [Strategy(args.strategy or DEFAULT_STRATEGY.value)]

    # Run selected combinations
    for sut in suts:
        for strategy in strategies:
            run_experiment(sut, strategy)