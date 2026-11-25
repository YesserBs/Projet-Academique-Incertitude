"""Test manuel de connexion OpenRouter.  Usage : python ia/scripts/test_openrouter.py [--model ...]"""
import sys

from llm_probe import run_cli

if __name__ == "__main__":
    sys.exit(run_cli("openrouter"))
