# Milestone 0: re-execution divergence

An early side experiment, on CPU. `milestone0.py` asks whether re-running a model separates the real model from
a fake one: half precision, weights with added noise, or a different model. It records how far each one's token
log-probabilities drift from the original run (`records.json`, `divergences.json`, `separation.png`). It is not
part of the attestation results.
