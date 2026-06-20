.PHONY: setup warm doctor demo index-demo clean

setup:
	bash setup.sh

warm:
	. .venv/bin/activate && python -c "from docpilot.config import load_config; from docpilot.embed import get_embedder; get_embedder(load_config()).embed_query(\x27warm\x27)"

doctor:
	. .venv/bin/activate && docpilot doctor

index-demo:
	. .venv/bin/activate && docpilot index https://docs.stripe.com/webhooks https://razorpay.com/docs/webhooks --max-pages 25

demo:
	. .venv/bin/activate && bash demo.sh

clean:
	. .venv/bin/activate && docpilot reset || true
