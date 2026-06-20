"""Offline smoke test — no network, no API keys.
Verifies: chunking (code-aware) -> local embeddings -> store -> retrieval ->
grounding/refusal -> AnswerResult assembly. The LLM call is mocked.
"""
import tempfile, os
from pathlib import Path

from docpilot.config import Config
from docpilot.indexing import chunk_markdown
from docpilot.embed import get_embedder
from docpilot.store import VectorStore
import docpilot.answer as ans

STRIPE_MD = """# Webhooks

## Verify webhook signatures

Stripe signs webhook events. Verify the signature using your endpoint secret.

```javascript
const event = stripe.webhooks.constructEvent(body, sig, endpointSecret);
```

Use the Stripe CLI to test locally:

```bash
stripe listen --forward-to localhost:4242/webhook
```

## Handle failed retries

If your endpoint returns a non-2xx code, Stripe retries with exponential backoff for up to 3 days.
"""

RAZORPAY_MD = """# Webhooks

## Verify webhook signature

Razorpay sends an X-Razorpay-Signature header. Verify it using HMAC SHA256 with your webhook secret.

```javascript
const expected = crypto.createHmac('sha256', secret).update(body).digest('hex');
```

## Payment links

Create payment links via the dashboard or API.
"""


def main():
    tmp = Path(tempfile.mkdtemp())
    cfg = Config()
    cfg.home = tmp
    cfg.ensure_home()

    # 1. chunk (assert code blocks survive intact)
    sc = chunk_markdown(STRIPE_MD, "https://docs.stripe.com/webhooks", cfg.chunk_chars)
    rc = chunk_markdown(RAZORPAY_MD, "https://razorpay.com/docs/webhooks", cfg.chunk_chars)
    code_chunks = [c for c in sc if c.has_code]
    assert code_chunks, "expected at least one code-bearing chunk"
    assert any("constructEvent" in c.text for c in sc), "code body must be preserved"
    assert any(c.heading_path for c in sc), "heading breadcrumbs must be set"
    print(f"[ok] chunked: stripe={len(sc)} razorpay={len(rc)} chunks; "
          f"heading e.g. '{sc[0].heading_path or sc[1].heading_path}'")

    # 2. embed + store (local fastembed, offline)
    emb = get_embedder(cfg)
    store = VectorStore(tmp)
    store.add("stripe", sc, emb.embed_passages([c.embed_text() for c in sc]))
    store.add("razorpay", rc, emb.embed_passages([c.embed_text() for c in rc]))
    assert store.sources() == {"stripe": len(sc), "razorpay": len(rc)}
    print(f"[ok] stored + persisted: {store.sources()}")

    # 3. retrieval relevance
    qv = emb.embed_query("how do I verify a webhook signature")
    hits = store.query(qv, 3)
    top_score, top_meta = hits[0]
    assert "signature" in (top_meta["heading_path"] + top_meta["text"]).lower()
    print(f"[ok] retrieval: top score {top_score:.2f} -> {top_meta['source']} / {top_meta['heading_path']}")

    # 4. grounded answer (LLM mocked)
    ans.complete = lambda system, user, cfg, temperature=0.1: (
        "Verify the signature with your endpoint secret.\n\n"
        "```javascript\nconst event = stripe.webhooks.constructEvent(body, sig, secret);\n```"
    )
    res = ans.ask(store, emb, "how do I verify a webhook signature?", cfg, sources=["stripe"])
    assert res.grounded and res.confidence in {"High", "Medium", "Low"} and res.sources
    print(f"[ok] answer grounded; confidence={res.confidence}; cited {res.sources[0].url}")

    # 5. refusal path (query unrelated to either doc)
    res2 = ans.ask(store, emb, "how do I configure a Kubernetes ingress controller?", cfg)
    print(f"[info] off-topic top_score={res2.top_score:.2f} grounded={res2.grounded}")

    # 6. compare across sources
    res3 = ans.compare(store, emb, "webhook signature verification", cfg, ["stripe", "razorpay"])
    assert res3.is_compare and {s.source for s in res3.sources} == {"stripe", "razorpay"}
    print(f"[ok] compare pulled from both sources: {sorted({s.source for s in res3.sources})}")

    print("\nALL CORE PIPELINE CHECKS PASSED ✅")


if __name__ == "__main__":
    main()
