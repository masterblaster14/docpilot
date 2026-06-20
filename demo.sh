#!/usr/bin/env bash
set -e
pause(){ echo; read -rp "  ↵ press enter… "; echo; }
S="${1:-https://docs.stripe.com/webhooks}"
R="${2:-https://razorpay.com/docs/webhooks}"
echo "════ Docpilot — docs copilot in your terminal ════"
echo "[1/5] Indexing Stripe + Razorpay webhook docs into a LOCAL knowledge base"; pause
docpilot index "$S" "$R" --max-pages 25
echo "[2/5] Ask — failed webhook retries"; pause
docpilot ask "how do I handle failed webhook retries?"
echo "[3/5] Ask — Node code for signature verification (explanation + code + command)"; pause
docpilot ask "give me the Node.js code to verify a webhook signature"
echo "[4/5] Compare — Stripe vs Razorpay (the side-by-side no single docs site gives you)"; pause
docpilot compare "webhook signature verification: Stripe vs Razorpay"
echo "[5/5] Grounding — ask something the docs do NOT cover (it refuses, doesn't hallucinate)"; pause
docpilot ask "how do I set up Apple Pay?"
echo; echo "════ done ════"
