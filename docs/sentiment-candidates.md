# Sentiment base models for entity-level tone (N3b)

Checked 12 Dec 2026 (board N3b) after the owner's decision that Aegis's use is
commercial (N3a, `docs/sentiment-licences.md`). The rule: a model is usable only if its
own licence **and** its base model's licence are MIT, Apache-2.0 or similar, at the
revision we would pin, **and** nothing it was fine-tuned on is non-commercial.

How it was checked: the Hub API (`/api/models/<repo>`) for the current commit, the
`license:` and `base_model:`/`dataset:` tags, and the model card's own `license:` line
read **at that commit** (`/<repo>/raw/<sha>/README.md`). Dataset licences from
`/api/datasets/<repo>`. No weights were downloaded and no `training_args.bin` (a pickle)
was opened. Re-check the card at the pin before any download: FinBERT gained its
non-commercial terms after the revision Aegis pinned.

## Kept: pretrained bases (fine-tune these ourselves)

| Model | Licence at pin | Pin (commit) | Weights | Notes |
| --- | --- | --- | --- | --- |
| `microsoft/deberta-v3-base` | MIT | `8ccc9b6f36199bec6961081d44eb72fb3f7353f3` | `pytorch_model.bin` only | **First choice.** Strongest of the base-size encoders on classification; 184M params (128K vocab). No safetensors: load once with `weights_only=True`, convert, and pin the converted file's SHA-256 |
| `microsoft/deberta-v3-large` | MIT | `64a8c8eab3e352a784c658aef62be1662607476f` | `.bin` only | If base is short of the bar and a GPU is available; 435M params |
| `microsoft/deberta-v3-small` | MIT | `a36c739020e01763fe789b4b85e2df55d6180012` | `.bin` only | CPU fallback for the light profile |
| `answerdotai/ModernBERT-base` | Apache-2.0 | `8949b909ec900327062f0ebf497f51aef5e6f0c8` | safetensors, ONNX | **Second choice.** 8,192-token context (whole filings), fast; needs `transformers>=4.48` (already the floor in `ml/models/requirements-local.txt`) |
| `answerdotai/ModernBERT-large` | Apache-2.0 | `45bb4654a4d5aaff24dd11d4781fa46d39bf8c13` | safetensors, ONNX | Large variant |
| `FacebookAI/roberta-base` | MIT | `e2da8e2f811d1448a5b465c236feacd80ffbac7b` | safetensors | Baseline the others must beat |
| `FacebookAI/roberta-large` | MIT | `722cf37b1afa9454edce342e7895e588b6ff1d59` | safetensors | |
| `distilbert/distilroberta-base` | Apache-2.0 | `fb53ab8802853c8e4fbdbcd0529f21fc6f459b2b` | safetensors | Smallest; light profile on CPU |
| `google-bert/bert-base-uncased` | Apache-2.0 | `86b5e0934494bd15c9632b12f734a8a67f723594` | safetensors | Reference only |
| `microsoft/mdeberta-v3-base` | MIT | `a0484667b22365f84929a935b5e50a51f71f159d` | `.bin` only | Multilingual, for Hindi headlines later |
| `FacebookAI/xlm-roberta-base` | MIT | `e73636d4f797dec63c3081bb6ed5c7b0bb3f2089` | safetensors | Multilingual alternative |
| `ai4bharat/IndicBERTv2-MLM-only` | MIT | `8598f13fe52443bc3fc054fcd665944560145b5c` | `.bin` only | 23 Indic languages + English. Model is MIT; its corpus (IndicCorp v2) states no licence on the Hub, so ask before relying on it |

None of these names a `base_model`: they are trained from scratch by their publishers,
so their own licence is the whole chain.

## Not kept

| Model | Card licence | Why it is out |
| --- | --- | --- |
| `ProsusAI/finbert` | CC BY-NC-SA 4.0 | Non-commercial (N3a). Still pinned in `config.py`, switched off (N3e) |
| `tahp0604/finbert-sentfin` | MIT on the card | Fine-tune of `ProsusAI/finbert` (see `sentiment-licences.md`) |
| `yiyanghkust/finbert-pretrain`, `yiyanghkust/finbert-tone` | none stated | No licence means no grant |
| `ahmedrachid/FinancialBERT`, `-Sentiment-Analysis` | none stated | No licence; the sentiment model is also trained on Financial PhraseBank |
| `mrm8488/distilroberta-finetuned-financial-news-sentiment-analysis` | Apache-2.0 | Fine-tuned on Financial PhraseBank, which is **CC BY-NC-SA 3.0** (`takala/financial_phrasebank`); the weights carry what they learned from it, the same reading as finbert-sentfin |
| `nickmuchi/deberta-v3-base-finetuned-finance-text-classification` | MIT | Same: trained on Financial PhraseBank |

## Allowed by their labels, but held (training data unclear)

| Model | Licence, base | Why held |
| --- | --- | --- |
| `yangheng/deberta-v3-base-absa-v1.1` (`10c9dff335a44073e1352360c3a7bc54dc58eb01`), `-large-absa-v1.1` | MIT; base DeBERTa-v3 (MIT) | Aspect-level sentiment, the closest task to ours, but trained on SemEval-2014/2016, MAMS "and more"; those sets' licences are not stated and SemEval data is usually research-only. Useful as a zero-shot comparison in a local experiment, not to ship |
| `soleimanian/financial-roberta-large-sentiment` (`f8804d31111d7c3569e88abaad6969918e858fbd`) | Apache-2.0; base RoBERTa-large (MIT) | Training corpus described (10-K/10-Q, transcripts, financial news) but not named; labels' source unknown |

## Training data, for N3c

| Dataset | Licence | Use |
| --- | --- | --- |
| SEntFiN 1.0 (`pyRis/SEntFiN`, `tasksource/sentfin`) | MIT for the annotations; headlines are The Economic Times' text | Training only, kept in `~/aegis-data`; never committed, shipped or published (owner, 12 Dec) |
| Financial PhraseBank | CC BY-NC-SA 3.0 | **Not used** |
| `TheFinAI/fiqa-sentiment-classification`, `zeroshot/twitter-financial-news-sentiment` | MIT on the Hub | Possible later additions; both are re-uploads, so check the original source's terms first |
| Aegis's own labels (N4 sheet, later rounds) | ours | The scoring set once the owner has reviewed N4; nothing is scored against it before that |

## Recommendation

Fine-tune `microsoft/deberta-v3-base` on SEntFiN as an entity-pair task (company name +
headline, one label per company), with `FacebookAI/roberta-base` as the baseline and
`answerdotai/ModernBERT-base` as the alternative if filings' full text is wanted. All
three are licence-clean at the pins above. The resulting weights are ours; publishing them
is a separate question, since they are trained on Economic Times headlines.
