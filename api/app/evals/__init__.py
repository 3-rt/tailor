"""Eval harness. Tests check the machinery, evals check the intelligence (spec section 6).

Nothing under app/pipeline may import from this package. Spec section 5 requires judge and eval
failures to stay advisory, and a one-way dependency is what makes that structural rather than
remembered. tests/test_boundaries.py enforces it.
"""
