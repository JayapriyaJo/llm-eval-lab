# Evals

Placeholder for later phases. Evals will run the assistant against questions with
known answers (from `data/docs/`) and measure quality, e.g.:

- Retrieval: does the right page appear in the top 3?
- Faithfulness: is the answer supported by the retrieved pages?
- Refusal: does it say "I don't know" for out-of-scope questions?
- Consistency: how much do answers vary across repeated runs?
