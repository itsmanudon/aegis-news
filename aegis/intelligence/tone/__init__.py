"""Entity-level tone (N3): one label per company per item.

The harness that trains Aegis's replacement for the non-commercial FinBERT model
(docs/sentiment-licences.md, docs/sentiment-candidates.md, docs/tone-training.md).
``data`` and ``metrics`` are plain Python and run in CI; ``train`` needs the optional
local ML environment (ml/models/requirements-local.txt).
"""
