"""Milestone 1 helper: which gateway models can this key use?

Prints:
  * how many model IDs ``GET /v1/models`` returns for the key,
  * the free promotion(s) and their daily token allowance,
  * details of the free chat models (to help pick CHAT_MODEL),
  * every embedding model, its price, and whether the key can use it.

Listing models costs nothing. The key is never printed (first 8 chars max).

Run from the repo root:
    uv run --project backend python scripts/list_models.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))  # find `app`

import httpx  # noqa: E402

from app.config import get_settings, mask  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
GATEWAY_ROOT = "https://api.experientiallabs.ai"


def usd_per_million(nano: int | None) -> str:
    return "-" if nano is None else f"${nano / 1e9:.2f}"


def main() -> None:
    settings = get_settings()
    headers = {"Authorization": f"Bearer {settings.EXPLABS_API_KEY.get_secret_value()}"}
    print(f"Key: {mask(settings.EXPLABS_API_KEY)}\n")

    with httpx.Client(headers=headers, timeout=30) as client:
        # 1) The OpenAI-compatible list: the IDs this key may call.
        v1 = client.get(f"{settings.EXPLABS_BASE_URL}/models")
        v1.raise_for_status()
        usable = {m["id"] for m in v1.json()["data"]}
        print(f"GET /v1/models -> {len(usable)} model IDs\n")

        # 2) The catalogue with prices and promotions (paginated, 500 per page).
        catalogue, promotions, offset = [], [], 0
        while True:
            page = client.get(f"{GATEWAY_ROOT}/api/models", params={"offset": offset}).json()
            catalogue += page["models"]
            promotions = promotions or page["promotions"]
            offset += page["limit"]
            if offset >= page["total"]:
                break

    by_slug = {m["model"]["slug"]: m for m in catalogue}

    print("Free promotions")
    free_slugs: list[str] = []
    for promo in promotions:
        if promo["free"]:
            free_slugs += promo["slugs"]
            print(
                f"  {promo['label']}: {', '.join(promo['slugs'])}\n"
                f"    per day: {promo['free_input_tokens_per_day']:,} input / "
                f"{promo['free_output_tokens_per_day']:,} output tokens"
            )

    print("\nFree chat models (candidates for CHAT_MODEL)")
    print(
        f"  {'slug':24} {'in /v1':7} {'context':>9} {'max out':>8} {'reasoning':9} "
        f"{'p50 latency':>11} {'tok/s':>6} {'list in/out per M'}"
    )
    for slug in free_slugs:
        entry = by_slug.get(slug)
        if not entry:
            print(f"  {slug:24} {'yes' if slug in usable else 'no':7} (not in catalogue)")
            continue
        m = entry["model"]
        p = (entry["providers"] or [{}])[0]
        latency = f"{p['latency_p50_ms']} ms" if p.get("latency_p50_ms") else "-"
        reasoning = str(m["supported_params"].get("reasoning", False))
        print(
            f"  {slug:24} {'yes' if slug in usable else 'no':7} {m['context_window'] or 0:>9,} "
            f"{m['max_output_tokens'] or 0:>8,} {reasoning:9} "
            f"{latency:>11} {p.get('throughput_tps') or '-':>6} "
            f"{usd_per_million(p.get('input_nano_usd_per_million'))}/"
            f"{usd_per_million(p.get('output_nano_usd_per_million'))}"
        )

    print("\nEmbedding models")
    found = False
    for slug, entry in sorted(by_slug.items()):
        m = entry["model"]
        if "embedding" not in (m["output_modalities"] or []) and "embed" not in slug:
            continue
        found = True
        p = (entry["providers"] or [{}])[0]
        print(
            f"  {slug:32} usable by key: {'yes' if slug in usable else 'no':3}  "
            f"available_to_org: {p.get('available_to_org')}  "
            f"price in: {usd_per_million(p.get('input_nano_usd_per_million'))}/M  "
            f"free: {'yes' if slug in free_slugs else 'no'}"
        )
    if not found:
        print("  none listed")
    target = settings.EXPLABS_EMBEDDING_MODEL
    print(f"\n{target}: {'usable by this key' if target in usable else 'NOT usable by this key'}")


if __name__ == "__main__":
    main()
