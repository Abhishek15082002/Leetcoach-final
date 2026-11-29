"""Recommender v1: transparent rules. Every pick comes with the reason it was chosen.

Later (step 10) a LightGBM model trained on real outcomes ("did they solve it within
7 days?") will fine-tune the scores; these rules stay as the explainable baseline.
"""
