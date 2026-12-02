"""QLoRA fine-tuning (Transformers + PEFT + TRL).

    pip install -r requirements-training.txt
    python training/train_lora.py --config configs/qlora_qwen2_5_1_5b.yaml

The heavy imports are inside main() so the rest of the package stays importable without a GPU stack.
This script has not been run on real hardware in this repository.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sdlc_llm.data import load_jsonl  # noqa: E402
from sdlc_llm.schema import TASKS  # noqa: E402


def to_messages(rec: dict[str, Any]) -> dict[str, Any]:
    """One chat example: the task instruction, the input, and the JSON answer."""
    return {
        "messages": [
            {"role": "system", "content": TASKS[rec["task"]][0]},
            {"role": "user", "content": rec["input"]},
            {"role": "assistant", "content": json.dumps(rec["output"], ensure_ascii=False)},
        ]
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, required=True)
    args = ap.parse_args()

    import torch  # noqa: PLC0415
    import yaml  # noqa: PLC0415
    from datasets import Dataset  # noqa: PLC0415
    from peft import LoraConfig  # noqa: PLC0415
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig  # noqa: PLC0415
    from trl import SFTConfig, SFTTrainer  # noqa: PLC0415

    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    q, lo, tr = cfg["quantization"], cfg["lora"], cfg["training"]

    tokenizer = AutoTokenizer.from_pretrained(cfg["base_model"])
    model = AutoModelForCausalLM.from_pretrained(
        cfg["base_model"],
        quantization_config=BitsAndBytesConfig(
            load_in_4bit=q["load_in_4bit"],
            bnb_4bit_quant_type=q["quant_type"],
            bnb_4bit_compute_dtype=getattr(torch, q["compute_dtype"]),
        ),
        device_map="auto",
    )
    train = Dataset.from_list([to_messages(r) for r in load_jsonl(Path(cfg["train_file"]))])
    val = Dataset.from_list([to_messages(r) for r in load_jsonl(Path(cfg["validation_file"]))])

    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=train,
        eval_dataset=val,
        peft_config=LoraConfig(
            r=lo["r"],
            lora_alpha=lo["alpha"],
            lora_dropout=lo["dropout"],
            target_modules=lo["target_modules"],
            task_type="CAUSAL_LM",
        ),
        args=SFTConfig(
            output_dir=cfg["output_dir"],
            num_train_epochs=tr["epochs"],
            per_device_train_batch_size=tr["per_device_batch_size"],
            gradient_accumulation_steps=tr["gradient_accumulation_steps"],
            learning_rate=tr["learning_rate"],
            max_length=tr["max_seq_length"],
            warmup_ratio=tr["warmup_ratio"],
            gradient_checkpointing=tr["gradient_checkpointing"],
            seed=tr["seed"],
            logging_steps=tr["logging_steps"],
            eval_strategy="epoch",
            save_strategy="epoch",
            report_to="none",
        ),
    )
    trainer.train()
    trainer.save_model(cfg["output_dir"])
    # Record exactly what produced these weights, next to the weights.
    (Path(cfg["output_dir"]) / "training_config.yaml").write_text(
        args.config.read_text(encoding="utf-8"), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
