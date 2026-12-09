"""
llm/client.py — the one place MMA talks to Ollama.

Thin on purpose. Everything that decides *what* to ask lives in the feature
modules (draft.py and whatever follows); this only knows how to ask, how long to
wait, and how to say "the model is not there" without taking the caller down.

────────────────────────────────────────────────────────────────────────────────
WHY THE MODEL CHOICE IS A SETTING AND NOT A CONSTANT
────────────────────────────────────────────────────────────────────────────────
The size of the model is the single biggest thing about whether any of this is
usable, and it is decided by how much of it fits in the GPU. Measured on this
machine (RTX 5070 Ti, 16GB):

    qwen3.6:latest    23 GB   41%/59% CPU/GPU     0.7 tok/s   20.7s to load
    mistral-nemo:12b  7.5 GB  100% GPU          102.7 tok/s    2.2s to load

Same machine, same prompt, 147x apart. Everything above ~14GB spills onto the CPU
and stops being interactive at all — a one-sentence reply took 82 seconds on the
23GB model. So `Model` is a setting you will want to change when you change
cards, and the failure it protects against is not subtle.

`KeepAlive` matters nearly as much in practice. Ollama unloads an idle model
after 5 minutes by default, and reloading is the 2.2s above — which lands on
whichever message you happened to send after a coffee. Holding it resident costs
7.5GB of VRAM and nothing else.

────────────────────────────────────────────────────────────────────────────────
TWO WAYS TO ASK: OLLAMA'S OWN API, OR ANY OPENAI-COMPATIBLE ONE
────────────────────────────────────────────────────────────────────────────────
`[Ollama] Api = ollama` (the default) talks to Ollama's /api/chat. `openai` talks
to `[OpenAI] BaseUrl` + /chat/completions instead: Ollama's own /v1, a rented GPU
pod (vLLM), anything that speaks it. Mockfloww always uses `openai` (Silly's spec,
2026-12-04: models only through an OpenAI-compatible endpoint, the URL a setting),
by setting API_OVERRIDE in its own process.

Gemma 4 (Artemis) over /v1 IGNORES `think: false` and spends every token thinking
(content ""): `[OpenAI] ReasoningEffort = none` is what turns it off there
(measured 2026-12-04, Ollama 0.40.19). Blank = do not send it, for servers that
refuse the field.

────────────────────────────────────────────────────────────────────────────────
IT NEVER RAISES AT THE CALLER
────────────────────────────────────────────────────────────────────────────────
`chat()` returns (text, error). A drafter that throws when Ollama is not running
is a hotkey that throws while you are working, so the failure is a value here.
Nothing in MMA should ever be *blocked* by the AI being unavailable.
"""
from __future__ import annotations
# ── MMA folders this file imports from (folder move, 2026-12-05) ──
import sys as _mma_sys
from pathlib import Path as _MmaPath
for _mma_d in ("src/core/system",):
    _mma_d = str(_MmaPath(__file__).resolve().parents[3] / _mma_d)
    if _mma_d not in _mma_sys.path:
        _mma_sys.path.insert(0, _mma_d)
# ── end MMA folders ──

import configparser
import json
import urllib.error
import urllib.request
from pathlib import Path
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[3] / "src" / "core" / "system"))
import mmapaths as UD  # noqa: E402  every userdata path, named once

# userdata\ is where every MMA setting the machine owns lives, and it is
# gitignored — same place autoword.ini and the typelog corpus sit.
MMA_ROOT = Path(__file__).resolve().parents[3]
USERDATA = UD.USERDATA
INI = UD.LLM_INI

DEFAULT_INI = """\
; MMA — local AI (Ollama). Changes apply the next time a feature runs.
;
; Nothing here reaches the internet: Ollama serves on localhost and the model
; runs on your GPU. That is the whole point of it being local.

[Ollama]
; Where Ollama listens. The default is its own default.
Host = http://127.0.0.1:11434

; WHICH MODEL. This is the setting that decides whether any of this is usable.
; It must fit in your GPU with room for context, or it silently spills onto the
; CPU and gets ~100x slower. Measured here on a 16GB card:
;     mistral-nemo:12b   7.5 GB   100% GPU    102 tok/s     <- usable
;     qwen3.6:latest      23 GB   41% on CPU  0.7 tok/s     <- not
; Check yours with:  ollama ps
Model = mistral-nemo:12b

; How long Ollama holds the model in VRAM after a request. Shorter means the
; next request after a gap pays the load time (~2s) again. "-1" holds it for
; ever, "0" unloads immediately.
KeepAlive = 30m

; Give up after this long. Generous on purpose: workflows that work beat fast
; ones, so a bigger model that takes 1-2 minutes (or spills onto the CPU) must
; still finish rather than fail. Lower it only to debug a hung Ollama.
TimeoutMs = 300000

[Draft]
; How many alternative replies to offer.
Count = 3

; Higher is more varied and less predictable. Below ~0.7 the replies start
; repeating each other, which defeats offering three.
Temperature = 0.9

; Cap on reply length, in tokens. A chat reply is short; this is a guard against
; the model writing an essay, not a target.
MaxTokens = 80

; Who she is, in your words. This is the highest-leverage line in the file —
; edit it until the replies sound like the model you are writing as.
Persona = a flirty, playful adult creator talking to a paying fan

[Grammar]
; Fix-grammar keys (hotkeys.ini [util] fixGrammarCasual / fixGrammarAlice).
; Low on purpose: a proofreader should give the same answer every time. Above
; ~0.5 it starts rephrasing instead of correcting.
Temperature = 0.2

; Which model proofreads. Pinned to the plain model on purpose: [Ollama] Model
; above may become a roleplay model for suggestions, and that is the wrong tool
; for proofreading. Blank = use [Ollama] Model.
Model = mistral-nemo:12b

[OpenAI]
; Used when [Ollama] Api = openai, and always by Mockfloww. Ollama serves one
; itself at /v1; a rented pod gives you its own URL and key.
BaseUrl = http://127.0.0.1:11434/v1
Key =
; "none" turns thinking off on Gemma 4 models over /v1. Blank = not sent.
ReasoningEffort = none
"""


def _cfg() -> configparser.ConfigParser:
    """The ini, written with commented defaults the first time it is needed."""
    if not INI.exists():
        USERDATA.mkdir(parents=True, exist_ok=True)
        INI.write_text(DEFAULT_INI, encoding="utf-8")
    cp = configparser.ConfigParser()
    # Persona and friends are prose and may contain a colon or a percent sign;
    # neither should be read as ini syntax.
    cp.read(INI, encoding="utf-8")
    return cp


def get(section: str, key: str, fallback: str = "") -> str:
    return _cfg().get(section, key, fallback=fallback, raw=True).strip()


def get_int(section: str, key: str, fallback: int) -> int:
    try:
        return int(float(get(section, key, str(fallback))))
    except ValueError:
        return fallback


def get_float(section: str, key: str, fallback: float) -> float:
    try:
        return float(get(section, key, str(fallback)))
    except ValueError:
        return fallback


def host() -> str:
    return get("Ollama", "Host", "http://127.0.0.1:11434").rstrip("/")


# Set by a CLI's --model to try a model without editing llm.ini (comparisons).
MODEL_OVERRIDE = ""
# "openai" in a process that must use the OpenAI-compatible endpoint (Mockfloww).
API_OVERRIDE = ""


def api() -> str:
    return (API_OVERRIDE or get("Ollama", "Api", "ollama")).lower()


def base_url() -> str:
    return get("OpenAI", "BaseUrl", "http://127.0.0.1:11434/v1").rstrip("/")


def endpoint() -> str:
    """Where requests go, for a status line."""
    return base_url() if api() == "openai" else host()


def _headers() -> dict:
    h = {"Content-Type": "application/json"}
    key = get("OpenAI", "Key", "")
    if api() == "openai" and key:
        h["Authorization"] = "Bearer " + key
    return h


def models() -> list[str]:
    """The models the endpoint has (Ollama: pulled; OpenAI: /models). [] if down."""
    try:
        if api() == "openai":
            r = json.loads(urllib.request.urlopen(urllib.request.Request(
                base_url() + "/models", headers=_headers()), timeout=3).read())
            return sorted(m.get("id", "") for m in r.get("data", []))
        r = json.loads(urllib.request.urlopen(host() + "/api/tags", timeout=3).read())
        return sorted(m.get("name", "") for m in r.get("models", []))
    except Exception:
        return []


def model() -> str:
    return MODEL_OVERRIDE or get("Ollama", "Model", "mistral-nemo:12b")


def _post(path: str, payload: dict, timeout: float):
    base = base_url() if api() == "openai" else host()
    req = urllib.request.Request(base + path, json.dumps(payload).encode(), _headers())
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def reachable() -> tuple[bool, str]:
    """Is Ollama up, and is the configured model actually pulled?

    Both halves matter and they fail differently: no server is "start Ollama",
    a missing model is "ollama pull X". Reporting one as the other sends you
    looking in the wrong place.
    """
    try:
        if api() == "openai":
            r = json.loads(urllib.request.urlopen(urllib.request.Request(
                base_url() + "/models", headers=_headers()), timeout=3).read())
            names = {m.get("id", "") for m in r.get("data", [])}
        else:
            req = urllib.request.Request(host() + "/api/tags")
            tags = json.loads(urllib.request.urlopen(req, timeout=3).read())
            names = {m.get("name", "") for m in tags.get("models", [])}
    except Exception as e:
        return False, f"the model server is not answering on {endpoint()} ({e.__class__.__name__})"
    want = model()
    if want not in names and f"{want}:latest" not in names:
        have = ", ".join(sorted(names)) or "none"
        return False, f"model {want!r} is not pulled (installed: {have})"
    return True, f"{want} ready"


def chat(messages: list[dict], *, temperature: float = 0.8,
         max_tokens: int = 120, use_model: str = "",
         fmt: dict | str | None = None, keep_alive: str | None = None) -> tuple[str, str]:
    """Ask the model. Returns (text, error) — exactly one of them is non-empty.

    `use_model` lets one feature run a different model from [Ollama] Model —
    the grammar fixer keeps a plain model for proofreading while suggestions
    use a roleplay one. Empty = the shared setting.

    `fmt` is Ollama's `format`: "json", or a JSON schema the reply must match
    (nextmove.py uses one, so the step is always one of its names).

    Never raises. A hotkey that throws because a background service is down is
    worse than one that says so.
    """
    timeout = get_int("Ollama", "TimeoutMs", 300000) / 1000.0
    if api() == "openai":
        return _chat_openai(messages, temperature, max_tokens, use_model, fmt, timeout)
    payload = {
        "model": use_model or model(),
        "messages": messages,
        "stream": False,
        # Background jobs (AutoNote) pass keep_alive="0": the model leaves RAM the
        # moment they finish, instead of squatting there (2026-11-27: Artemis held
        # ~half the RAM and CPU at idle because every note restarted a 30m clock).
        "keep_alive": keep_alive if keep_alive is not None else get("Ollama", "KeepAlive", "5m"),
        "options": {"temperature": temperature, "num_predict": max_tokens},
        # Gemma 4 models (Artemis) think by default and spend the whole
        # max_tokens reasoning: content came back "" on every call. Models
        # without a thinking mode ignore this (checked on Rocinante).
        "think": False,
    }
    # CPU cores the model may use for the part that doesn't fit the GPU. Ollama's
    # default is every physical core, which pegs the machine while Infloww and the
    # OCR also need it. 0 = let Ollama decide.
    threads = get_int("Ollama", "Threads", 8)
    if threads > 0:
        payload["options"]["num_thread"] = threads
    if fmt:
        payload["format"] = fmt
    try:
        r = _post("/api/chat", payload, timeout)
    except urllib.error.URLError as e:
        ok, why = reachable()
        return "", why if not ok else f"request failed: {e}"
    except Exception as e:
        return "", f"request failed: {e.__class__.__name__}: {e}"
    text = (r.get("message") or {}).get("content", "").strip()
    if not text:
        return "", "the model returned nothing"
    return text, ""


def _chat_openai(messages, temperature, max_tokens, use_model, fmt, timeout) -> tuple[str, str]:
    """The same request over /chat/completions. keep_alive and num_thread are
    Ollama's own and have no OpenAI form: the server decides."""
    payload = {"model": use_model or model(), "messages": messages, "stream": False,
               "temperature": temperature, "max_tokens": max_tokens}
    effort = get("OpenAI", "ReasoningEffort", "none")
    if effort:
        payload["reasoning_effort"] = effort
    if fmt == "json":
        payload["response_format"] = {"type": "json_object"}
    elif isinstance(fmt, dict):
        payload["response_format"] = {"type": "json_schema",
                                      "json_schema": {"name": "reply", "schema": fmt, "strict": True}}
    try:
        r = _post("/chat/completions", payload, timeout)
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            body = ""
        return "", f"request failed: HTTP {e.code} {body}"
    except urllib.error.URLError as e:
        ok, why = reachable()
        return "", why if not ok else f"request failed: {e}"
    except Exception as e:
        return "", f"request failed: {e.__class__.__name__}: {e}"
    try:
        text = (r["choices"][0]["message"].get("content") or "").strip()
    except (KeyError, IndexError, TypeError):
        return "", f"unexpected answer: {str(r)[:200]}"
    if not text:
        return "", "the model returned nothing"
    return text, ""


def warm() -> str:
    """Load the model now, so the first real request does not pay for it."""
    ok, why = reachable()
    if not ok:
        return why
    _text, err = chat([{"role": "user", "content": "hi"}], max_tokens=1)
    return err or f"{model()} warm"


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(f"ini   : {INI}")
    if "--openai" in sys.argv:
        API_OVERRIDE = "openai"
    print(f"api   : {api()} -> {endpoint()}")
    print(f"model : {model()}")
    ok, why = reachable()
    print(f"status: {'OK' if ok else 'DOWN'} — {why}")
