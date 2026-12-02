# Cross-Lingual Faithfulness Judge

**Does African-language adaptation make a 4B model better at catching errors in Hausa translations, and which kinds of error does it catch or miss?**

Health information in Nigeria is often machine-translated from English into Hausa. A translation that changes a dose or context is dangerous and often hard to catch without a fluent reviewer.

## What I'm testing

- **Test** So given an English health sentence and a Hausa translation, the model answers PASS (faithful) or FAIL (meaning changed).
- **Models:** [AfriqueQwen3.5-4B-50Langs-Instruct-v1](https://huggingface.co/McGill-NLP/AfriqueQwen3.5-4B-50Langs-Instruct-v1) (McGill NLP, adapted to African languages) against Qwen3.5-4B, the same base model without that adaptation.


The dataset, method, results and comparison will be added as the experiment runs. Working notes are in [lab_notes.md](lab_notes.md).
