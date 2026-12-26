"""Deploy with modal deploy -m pricing_service.app."""

import os
import re

import modal
from dotenv import load_dotenv

load_dotenv(".env")
app = modal.App(os.getenv("PRICER_MODAL_APP", "pricer-service"))
image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "torch>=2.6,<3",
        "transformers>=4.55,<5",
        "bitsandbytes>=0.46",
        "accelerate>=1,<2",
        "peft>=0.17,<0.19",
        "python-dotenv",
    )
    .env({"HF_HUB_CACHE": "/cache"})
)
BASE = "meta-llama/Llama-3.2-3B"
ADAPTER = "ed-donner/price-2025-11-28_18.47.07"
REVISION = "b19c8bfea3b6ff62237fbb0a8da9779fc12cefbd"


def parse_price(output: str) -> float:
    match = re.match(r"\s*\$?\s*(\d+(?:,\d{3})*(?:\.\d+)?)", output)
    if not match or (amount := float(match[1].replace(",", ""))) <= 0:
        raise ValueError("Expected a positive price")
    return amount


@app.cls(
    image=image,
    gpu="T4",
    timeout=1800,
    min_containers=0,
    secrets=[modal.Secret.from_name("huggingface-secret")],
    volumes={"/cache": modal.Volume.from_name("hf-hub-cache", create_if_missing=True)},
)
class Pricer:
    @modal.enter()
    def setup(self):
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

        self.tokenizer = AutoTokenizer.from_pretrained(BASE)
        quant = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_quant_type="nf4",
        )
        base = AutoModelForCausalLM.from_pretrained(
            BASE, quantization_config=quant, device_map="auto"
        )
        self.model = PeftModel.from_pretrained(base, ADAPTER, revision=REVISION).eval()

    @modal.method()
    def price(self, description: str) -> float:
        import torch

        prompt = f"What does this cost to the nearest dollar?\n\n{description}\n\nPrice is $"
        tokens = self.tokenizer.encode(prompt, return_tensors="pt").to("cuda")
        with torch.inference_mode():
            output = self.model.generate(
                tokens, max_new_tokens=5, do_sample=False, pad_token_id=self.tokenizer.eos_token_id
            )
        return parse_price(
            self.tokenizer.decode(output[0, tokens.shape[1] :], skip_special_tokens=True)
        )
