import io
import coverage
import csv
import time
import random
import argparse
from statistics import mean, stdev
from pathlib import Path
from datetime import datetime

# Capture coverage of SUT initialization
import_cov = coverage.Coverage(
    source=["json5", "tomlkit", "toml_sort", "json_repair"],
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


# Run a single independent experiment
def run_experiment(sut, strategy, seed):
    random.seed(seed)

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
                "inputs": i,
                "coverage_pct": pct,
                "elapsed_seconds": total_time,
                "accepted": accepted,
                "rejected": rejected,
                "crashes": crashes,
                "mutated": mutated_count,
                "mean_fuzz_length": mean(fuzz_lengths)
            })

            fuzz_lengths.clear()

    return results, cov


# Calculate mean and standard deviation across repetitions
def aggregate_results(all_results, sut, strategy, run_id):
    aggregated = []

    metrics = [
        "coverage_pct",
        "elapsed_seconds",
        "accepted",
        "rejected",
        "crashes",
        "mutated",
        "mean_fuzz_length"
    ]

    # Group results by checkpoint
    for checkpoint_results in zip(*all_results):
        row = {
            "run_id": run_id,
            "parser": sut.value,
            "strategy": strategy.value,
            "repetitions": len(all_results),
            "inputs": checkpoint_results[0]["inputs"]
        }

        # Aggregate each metric across runs
        for metric in metrics:
            values = [result[metric] for result in checkpoint_results]

            row[metric] = round(mean(values), 4)
            row[f"{metric}_std"] = (
                round(stdev(values), 4)
                if len(values) > 1
                else None
            )

        aggregated.append(row)

    return aggregated


# Run multiple experiments and export aggregated results
def run_repeated_experiment(sut, strategy, repetitions):
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    all_results = []

    print(f"\n{sut.value} / {strategy.value}:")

    # Run independent experiments using different seeds
    for repetition in range(repetitions):
        results, cov = run_experiment(
            sut,
            strategy,
            seed=repetition
        )

        all_results.append(results)

        final = results[-1]

        print(
            f"  Run {repetition + 1}/{repetitions}: "
            f"Coverage: {final['coverage_pct']:.2f}% | "
            f"Time: {final['elapsed_seconds']:.3f}s"
        )

    # Aggregate results
    results = aggregate_results(
        all_results,
        sut,
        strategy,
        run_id
    )

    # Export aggregated CSV
    output_dir = Path("results")
    output_dir.mkdir(exist_ok=True)

    filename = output_dir / (
        f"{run_id}_{sut.value}_{strategy.value}_{repetitions}runs.csv"
    )

    with filename.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)

    # Print aggregated experiment summary
    final = results[-1]

    print("  Average results:")
    print(f"    Coverage: {final['coverage_pct']:.2f}%")
    print(f"    Time: {final['elapsed_seconds']:.3f}s")

    if repetitions > 1:
        print(f"    Coverage std: {final['coverage_pct_std']:.4f}")
        print(f"    Time std: {final['elapsed_seconds_std']:.3f}s")

    print(f"    Accepted: {final['accepted']:.1f}")
    print(f"    Rejected: {final['rejected']:.1f}")
    print(f"    Crashes: {final['crashes']:.1f}")
    print(f"    Mutated: {final['mutated']:.1f}")
    print(f"    Mean input length: {final['mean_fuzz_length']:.2f}")
    print(f"    Saved: {filename}")

    # Export coverage reports from the final repetition
    parser_file = SUT_CONFIG[sut][3]
    parser_files = (
        parser_file if isinstance(parser_file, list)
        else [parser_file]
    )

    cov.html_report(
        directory=str(
            output_dir /
            f"{run_id}_{sut.value}_{strategy.value}_last_run_html"
        ),
        include=parser_files,
        show_contexts=False
    )

    cov.json_report(
        include=parser_files,
        outfile=str(
            output_dir /
            f"{run_id}_{sut.value}_{strategy.value}_last_run_coverage.json"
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

    cli.add_argument(
        "repetitions",
        nargs="?",
        type=int,
        default=1
    )

    args = cli.parse_args()

    if args.repetitions < 1:
        cli.error("Repetitions must be at least 1")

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
            run_repeated_experiment(
                sut,
                strategy,
                args.repetitions
            )