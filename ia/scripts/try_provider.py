"""Essai manuel de la couche commune (V0.2) avec les vraies clés du .env.

Exemples :
  python ia/scripts/try_provider.py groq
  python ia/scripts/try_provider.py openrouter --model meta-llama/llama-3.3-70b-instruct:free
  python ia/scripts/try_provider.py --catalog --free            # modèles gratuits OpenRouter
  python ia/scripts/try_provider.py --catalog --query llama
"""
import argparse
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from backend.providers import build_registry, call_llm  # noqa: E402
from backend.providers.common import ProviderError  # noqa: E402
from backend.providers.openrouter_client import fetch_catalog, filter_catalog  # noqa: E402


def load_env():
    """Lecture minimale du .env pour cet essai manuel (sans dépendre du back-end)."""
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(ROOT, ".env"))
    except ImportError:
        print("python-dotenv manquant : variables d'environnement du shell uniquement")
    try:
        timeout = float(os.getenv("LLM_TIMEOUT_SECONDS") or 45)
    except ValueError:
        timeout = 45.0
    keys = {"groq": os.getenv("GROQ_API_KEY"), "openrouter": os.getenv("OPENROUTER_API_KEY")}
    models = {"groq": os.getenv("GROQ_MODEL") or "openai/gpt-oss-20b",
              "openrouter": os.getenv("OPENROUTER_DEFAULT_MODEL") or "openai/gpt-oss-20b"}
    return keys, models, timeout


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("provider", nargs="?", choices=["groq", "openrouter"])
    ap.add_argument("--model")
    ap.add_argument("--prompt", default="Réponds en une phrase : quelle est la capitale de la France ?")
    ap.add_argument("--catalog", action="store_true", help="liste le catalogue OpenRouter")
    ap.add_argument("--query", default="", help="filtre du catalogue (nom, fournisseur, id)")
    ap.add_argument("--free", action="store_true", help="catalogue : modèles gratuits seulement")
    args = ap.parse_args()

    keys, models_by_provider, timeout = load_env()

    if args.catalog:
        try:
            models = filter_catalog(fetch_catalog(timeout), args.query, args.free)
        except ProviderError as e:
            print(f"[catalogue] ÉCHEC  code={e.code}  {e.message}")
            return 1
        for m in models:
            print(f"{'GRATUIT' if m['is_free'] else 'payant ':8} {m['id']}")
        print(f"\n{len(models)} modèle(s)")
        return 0

    if not args.provider:
        ap.error("indiquer groq ou openrouter (ou --catalog)")
    model = args.model or models_by_provider[args.provider]
    result = call_llm(build_registry(keys), args.provider, model,
                      [{"role": "user", "content": args.prompt}], timeout)
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
