"""Provider-agnostic LLM client. 'anthropic' uses Anthropic's API; every other provider speaks the OpenAI chat format."""
import time
import requests

PRESETS = {"groq": "https://api.groq.com/openai/v1",
           "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
           "xai": "https://api.x.ai/v1",
           "openrouter": "https://openrouter.ai/api/v1",
           "ollama": "http://localhost:11434/v1",
           "openai": "https://api.openai.com/v1"}

def is_local(cfg):
    b = cfg.get("base_url") or PRESETS.get(cfg.get("provider"), "")
    return "localhost" in b or "127.0.0.1" in b

def _err(r):
    try:
        j = r.json(); e = j.get("error", j)
        return (e.get("message") if isinstance(e, dict) else str(e))[:250]
    except Exception:
        return r.text[:250]

def complete(cfg, key, system, prompt, max_tokens=4000, retries=3):
    """Returns text or raises RuntimeError with a readable reason. Retries on rate limits (HTTP 429)."""
    prov = cfg.get("provider", "groq")
    if not cfg.get("model"): raise RuntimeError("No model name set. Choose a model in Settings -> AI model.")
    if prov == "anthropic":
        url, hdr = "https://api.anthropic.com/v1/messages", {"x-api-key": key, "anthropic-version": "2023-06-01"}
        body = {"model": cfg["model"], "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": prompt}]}
    else:
        base = (cfg.get("base_url") or PRESETS.get(prov, PRESETS["openai"])).rstrip("/")
        url, hdr = f"{base}/chat/completions", {"Authorization": f"Bearer {key or 'none'}"}
        body = {"model": cfg["model"], "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    for attempt in range(retries + 1):
        try:
            r = requests.post(url, headers=hdr, json=body, timeout=120)
        except requests.RequestException as e:
            raise RuntimeError(f"Could not reach {prov}: {type(e).__name__}. Check the base URL and your internet.")
        if r.status_code == 429 and attempt < retries:
            time.sleep(min(float(r.headers.get("retry-after") or 0) or 15 * (attempt + 1), 60)); continue
        break
    if not r.ok:
        hint = {401: " (API key rejected: copy it again, no spaces)", 403: " (key not allowed for this model)",
                404: " (model name or base URL wrong)", 429: " (free-tier limit reached; wait a minute or lower 'max new jobs per run')"}.get(r.status_code, "")
        raise RuntimeError(f"{prov} HTTP {r.status_code}: {_err(r)}{hint}")
    j = r.json()
    text = "".join(b.get("text", "") for b in j["content"]) if prov == "anthropic" else (j["choices"][0]["message"].get("content") or "")
    if not text.strip(): raise RuntimeError("The model returned an empty reply (some 'thinking' models use all tokens thinking). Try another model.")
    return text
