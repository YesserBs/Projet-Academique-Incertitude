```bash
python3 -m venv .venv
source .venv/bin/activate
cp .env.example .env
python server.py
xdg-open http://127.0.0.1:8766
```

```bash
dqp check incertitude.dqp.json --diagnostics json
dqp run incertitude.dqp.json --output resultat.json
```
