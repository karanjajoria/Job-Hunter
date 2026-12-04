"""Provider-agnostic LLM client. Providers: anthropic | openai (any OpenAI-compatible API, incl. Ollama/Groq/OpenRouter)."""
import requests

def complete(cfg, key, system, prompt, max_tokens=2500):
    prov = cfg.get("provider", "anthropic")
    if prov == "anthropic":
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=120,
            headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": cfg["model"], "max_tokens": max_tokens, "system": system,
                  "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"])
    base = (cfg.get("base_url") or "https://api.openai.com/v1").rstrip("/")
    r = requests.post(f"{base}/chat/completions", timeout=180,
        headers={"Authorization": f"Bearer {key or 'none'}"},
        json={"model": cfg["model"], "max_tokens": max_tokens,
              "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]
