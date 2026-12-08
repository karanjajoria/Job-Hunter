"""Provider-agnostic LLM client. 'anthropic' uses Anthropic's API; every other provider speaks the OpenAI chat format."""
import requests

PRESETS = {"groq": "https://api.groq.com/openai/v1",
           "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
           "openrouter": "https://openrouter.ai/api/v1",
           "ollama": "http://localhost:11434/v1",
           "openai": "https://api.openai.com/v1"}

def is_local(cfg):
    b = cfg.get("base_url") or PRESETS.get(cfg.get("provider"), "")
    return "localhost" in b or "127.0.0.1" in b

def complete(cfg, key, system, prompt, max_tokens=2500):
    prov = cfg.get("provider", "gemini")
    if prov == "anthropic":
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=120,
            headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": cfg["model"], "max_tokens": max_tokens, "system": system,
                  "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"])
    base = (cfg.get("base_url") or PRESETS.get(prov, PRESETS["openai"])).rstrip("/")
    r = requests.post(f"{base}/chat/completions", timeout=180,
        headers={"Authorization": f"Bearer {key or 'none'}"},
        json={"model": cfg["model"], "max_tokens": max_tokens,
              "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]
