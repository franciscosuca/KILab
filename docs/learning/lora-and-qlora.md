# LoRA and QLoRA: fine-tuning without changing every weight

**LoRA reduces what you train. QLoRA also reduces the memory needed to store the base model during training.** Both start with an existing model, not an empty one.

## Three ways to fine-tune

| Method | What learns? | How the base weights are stored |
| --- | --- | --- |
| Full fine-tuning | The base model's weights | Often 16-bit in mixed-precision training |
| LoRA (Low-Rank Adaptation) | Small adapters attached to selected layers | Often 16-bit; the base is frozen |
| QLoRA (Quantized Low-Rank Adaptation) | Small adapters attached to selected layers | Typically 4-bit; the base is frozen |

```text
Full fine-tuning  [ base weights: updated                     ]
LoRA              [ base weights: frozen, often 16-bit        ] + [ adapter: updated ]
QLoRA             [ base weights: frozen, typically 4-bit     ] + [ adapter: updated ]
```

Think of the base model as a read-only software library and a LoRA adapter as an extension. Fine-tuning trains the extension. During inference, the model uses the base and the adapter together, or a compatible export can merge the changes into one model. Different adapters can customize the same base for different tasks.

## What does “low-rank” mean?

Instead of learning an independent change to every number in a large weight matrix, LoRA learns two smaller matrices whose product gives the update. For a 4,096 × 4,096 weight matrix, a full update has **16,777,216** values. With rank 8, LoRA trains **65,536** values: 4,096 × 8 + 8 × 4,096. That's about **99.6% fewer trainable values for this matrix**, not a 99.6% reduction in total model size.

## What does the “Q” save?

Quantization stores the frozen base with fewer bits per weight. The original QLoRA technique stores the base in 4-bit NF4 and trains adapters at higher precision. A 4-bit base uses roughly one quarter of the raw weight storage of a 16-bit base.

| Model size | 16-bit base weights | 4-bit base weights |
| --- | ---: | ---: |
| 3B | 6 GB | 1.5 GB |
| 8B | 16 GB | 4 GB |
| 14B | 28 GB | 7 GB |
| 32B | 64 GB | 16 GB |
| 70B | 140 GB | 35 GB |

These are theoretical estimates in decimal GB: parameter count × bits per weight ÷ 8. They are **not** training RAM or VRAM estimates. Actual training also needs memory for activations, gradients, optimizer state, adapters, and quantization metadata. Quantization can also affect quality, so test on examples kept out of training.

## Example: adapt a model for technical documentation

1. Start with a general-purpose 8B model and collect examples of the writing style you want, such as ASD-STE100 technical instructions.
2. Keep some examples out of training. Train a LoRA adapter in a compatible framework, using a quantized base if memory is the main constraint.
3. Compare the adapted and unadapted models on the same held-out examples. Check whether the adapted model follows the style **without changing the facts**.
4. Save the adapter and record the exact base model revision. For LM Studio, use a supported export, such as merging and converting to GGUF if your model and tools support it. In this example, LM Studio runs the model after training; the training happens in a separate framework.

## LoRA, RAG, and quantization solve different problems

- **LoRA** teaches the model a behavior, such as a writing style or response format.
- **RAG (retrieval-augmented generation)** gives the model relevant documents when it answers, without training it on those documents.
- **Quantization** reduces the memory needed to store weights; it doesn't teach the model new behavior.
- **QLoRA** combines adapter training with a quantized frozen base. You can still add RAG if the application needs current or source-specific information.

## Further reading

- [LoRA paper](https://arxiv.org/abs/2106.09685)
- [QLoRA paper](https://arxiv.org/abs/2305.14314)
