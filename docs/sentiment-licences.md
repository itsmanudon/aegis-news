# Sentiment model and data licences (N3, licence check only)

Checked 11 December 2026. This page records what each licence allows. It is not legal
advice, and the owner makes the decision. Nothing was downloaded, trained or run for this
check.

## Decision (12 Dec 2026, board N3a)

The owner treats Aegis's use as **commercial**. `ProsusAI/finbert` is replaced, and so is
any model whose licence or base model is non-commercial. Until the N3 model exists:

- Sentiment is **off** in the `light` and `full` profiles (`AEGIS_AI_SENTIMENT_ENABLED`,
  default false). The stage and the pin stay in `aegis/intelligence/config.py`; the
  worker reports `analyze_sentiment` as `disabled` and signs no sentiment analysis.
  `python -m aegis.intelligence.models --download` no longer fetches the model unless
  `--with-sentiment` is given.
- The `offline` lexicon is Aegis's own and still runs (the public showcase uses it).
- Read contract v2 carries no document-level sentiment (`docs/feed.md`, "Contract v2").
- The N3 replacement is entity-level tone (N3g): one label per company, from a model the
  N3c harness trains on a licence-checked base. It runs only when switched on with a
  pinned local run (`docs/tone-training.md`, "Using a trained model").
- Candidate replacement bases: `docs/sentiment-candidates.md`.

## Summary

| | Licence on record | Commercial use | Redistribution | Catch |
| --- | --- | --- | --- | --- |
| SEntFiN 1.0 (dataset) | MIT, by the four authors | Yes, by MIT's terms | Yes, keep the notice | The headlines are Economic Times (and, per one card, Moneycontrol) text; MIT covers what the authors own, not the publishers' copyright |
| `tahp0604/finbert-sentfin` (model) | Card says MIT | Not safely | Not under MIT | Fine-tuned from `ProsusAI/finbert`, which is CC BY-NC-SA 4.0; the MIT label cannot remove those terms |
| `ProsusAI/finbert` (its base, and Aegis's `light` sentiment model today) | CC BY-NC-SA 4.0 | No | Only under the same licence, with attribution | Already in `aegis/intelligence/config.py` (see below) |

## SEntFiN 1.0

- What it is:
  - Sinha, Kedas, Kumar and Malo, *SEntFiN 1.0: Entity-Aware Sentiment Analysis for
    Financial News*, JASIST 73(9), 2022, doi:10.1002/asi.24634.
  - Preprint: arXiv 2305.12257.
  - 10,753 headlines with per-entity sentiment (2,847 have several entities), and a list
    of over 1,000 entities with about 5,000 name variants.
- Where it is: https://github.com/pyRis/SEntFiN. The repository holds `SEntFiN.csv`,
  `entity_list_comprehensive.csv`, `README.md` and `LICENSE`.
- Licence: the `LICENSE` file is MIT, "Copyright (c) 2021 Ankur Sinha, Satishwar Kedas,
  Rishu Kumar, Pekka Malo". GitHub reports the repository as MIT. The README adds no other
  terms.
- What MIT allows: use, copy, modify, merge, publish, distribute, sublicense and sell,
  for any purpose. The only condition is that the copyright and permission notice go with
  all copies or substantial portions. There is no warranty.
- The catch:
  - The headlines themselves were written by The Economic Times. The paper names it, and
    the `finbert-sentfin` card also names Moneycontrol.
  - The authors can license their annotations and entity list. They cannot license the
    publishers' text.
  - Times Group's own terms allow personal, non-commercial use (`docs/india-sources.md`).
  - Training on the set, or holding it locally, is a different question from republishing
    the headline text. Republishing it raises the same publisher-terms question the owner
    is already deciding for live ET, Business Standard and BusinessLine headlines.
- Copies on the Hub: `tasksource/sentfin` is a repackaging (MIT, pinned to the GitHub
  commit `eba4361`, with its own 80/10/10 split). It adds no rights beyond the original.

## finbert-sentfin

- Where it is: https://huggingface.co/tahp0604/finbert-sentfin
  - one person's account;
  - not gated;
  - about 1,100 downloads;
  - last updated 11 April 2026.
- What it is:
  - `ProsusAI/finbert` fine-tuned on 9,514 SEntFiN headlines. Headlines whose entities
    had conflicting sentiment were dropped.
  - Three classes: positive, negative, neutral.
  - The card reports weighted F1 0.873 on its own 15% validation split, which is not an
    independent test.
- It classifies the whole headline. It does not give a sentiment per entity, so a
  multi-company headline gets one tone for every company in it.
- The card's licence is MIT. But the card names the base model (`base_model:
  ProsusAI/finbert`), and the weights are a fine-tune of it, which makes them an
  adaptation under CC BY-NC-SA 4.0:
  - **NonCommercial**: no use primarily intended for commercial advantage or monetary
    compensation.
  - **ShareAlike**: adaptations must be shared under the same licence, so an MIT release
    is not allowed.
  - **Attribution**: credit the original and indicate changes.

  The fine-tuner could not relicense Prosus's weights as MIT. The safe reading is that
  CC BY-NC-SA 4.0 applies to this model.
- Files: `model.safetensors` (438 MB), the tokenizer, `config.json`, and
  `training_args.bin`. The last is a pickle, so load the safetensors only and never unpickle
  it.

## ProsusAI/finbert: already in Aegis

`aegis/intelligence/config.py` uses `ProsusAI/finbert` at revision `4556d13` for
sentiment in the `light` and `full` resource profiles. So this licence applies to Aegis
today, not only to N3. The model's history:

- At the pinned revision (23 May 2023) the card stated no licence. Without a licence, the
  default is that no rights are granted.
- On 12 October 2026 Prosus added terms:
  - "Copyright © MIH AI B.V."
  - The weights are CC BY-NC-SA 4.0: "This license restricts commercial use."
  - "Prosus makes no representation that any particular use is permitted and does not
    grant rights in third-party training data."
- The training data is the Financial PhraseBank (CC BY-NC-SA 3.0) and Reuters TRC2 (NIST
  access terms).

Neither revision gives a commercial licence. For non-commercial use, the current terms
allow use with attribution.

## What this means for N3

- **Allowed now, as far as these licences go:**
  - non-commercial, local evaluation of `finbert-sentfin` or FinBERT against the N4 tone
    labels once the owner has reviewed them;
  - using SEntFiN's annotations and entity list.

  Keep the attribution, and keep the headline text local.
- **Not allowed without more:**
  - shipping either model's output in a commercial product;
  - publishing a fine-tune under a permissive licence.
- **Decisions for the owner:**
  1. Is Aegis's use commercial? If yes, the current `light`/`full` sentiment model needs
     replacing as well, whatever N3 chooses.
  2. If commercial use is needed, the clean route is to fine-tune a permissively licensed
     base on SEntFiN annotations and score per entity, since SEntFiN is entity-level.
     Examples of such bases: `bert-base-uncased` or `roberta-base`, but check each card at
     the time. The publisher-text question about SEntFiN's headlines still needs the
     owner's answer.
  3. Whether to ask the SEntFiN authors, Times Group or Prosus for clarification or a
     commercial licence. Prosus's card says the research team cannot answer
     commercial-licence questions.

## Sources

- https://github.com/pyRis/SEntFiN (LICENSE, README)
- https://arxiv.org/abs/2305.12257
- https://huggingface.co/tahp0604/finbert-sentfin (README, file list)
- https://huggingface.co/ProsusAI/finbert (README now, README at revision 4556d13, commit history)
- https://huggingface.co/datasets/tasksource/sentfin
- https://creativecommons.org/licenses/by-nc-sa/4.0/
