"""Test manuel de connexion Groq.  Usage : python ia/scripts/test_groq.py [--model ...]"""
import sys

from llm_probe import run_cli

if __name__ == "__main__":
    sys.exit(run_cli("groq"))
