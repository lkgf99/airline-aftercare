"""Explicit paid/live native benchmark entry, never called by tests or setup.

Run in the complete pinned upstream environment with this project's root on PYTHONPATH.
Do not run with the vendor/tau2/src subset on PYTHONPATH.
"""
import argparse
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-model-calls", action="store_true")
    args, rest = parser.parse_known_args()
    if not args.allow_model_calls:
        parser.error("This command calls models and runs whole benchmark tasks. Explicit --allow-model-calls is required.")
    import tau2
    module = Path(tau2.__file__ or "").resolve()
    if "vendor" in module.parts:
        raise SystemExit("Use a complete pinned tau-bench installation, not the vendored domain subset.")
    from tau2.registry import registry
    from aftercare.tau_agent import create_aftercare_agent

    registry.register_agent_factory(create_aftercare_agent, "aftercare_native")
    # Reuse the upstream CLI entry point instead of copying its runner/evaluator.
    from importlib.metadata import distribution

    ep = next(e for e in distribution("tau2").entry_points if e.group == "console_scripts" and e.name == "tau2")
    command = ep.load()
    sys.argv = ["tau2", *rest]
    command()


if __name__ == "__main__":
    main()
