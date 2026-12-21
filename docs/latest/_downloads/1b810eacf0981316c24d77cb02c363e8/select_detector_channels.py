"""
Choose detectors for a rare population
======================================

Does side scatter improve the identification of extracellular vesicles
(EVs) among very low-density lipoproteins (VLDL)? Compare detector subsets
on a validation acquisition. Keep a third acquisition for the final estimate.
"""

import FlowCyPy as fcp
from FlowCyPy.units import ureg

# %%
# Separate the simulated sample from the target abundance
# -------------------------------------------------------
# Simulate equal concentrations to obtain examples of both classes.
# Project precision to an illustrative ratio of one EV per 100 VLDL.
# This changes the evaluation weights, leaving the optical simulation intact.

concentration = 1e8 * ureg.particle / ureg.mL
vesicles = fcp.samples.EV(concentration=concentration)
lipoproteins = fcp.samples.VLDL(concentration=concentration)

sample = fcp.Sample(populations=[vesicles, lipoproteins])

instrument = fcp.systems.FACSCanto()

experiment = fcp.Experiment(sample=sample, cytometer=instrument)
run = experiment.configured(duration=5 * ureg.ms, model="optical")

problem = fcp.classification.ClassificationProblem(
    positive_population="EV",
    negative_population="VLDL",
    abundance={"EV": 1, "VLDL": 100},
)

# %%
# Rank channel combinations
# -------------------------
# Each row is a simulated particle and each column is a collected power in
# watts. Average precision summarizes the precision–recall curve over all
# distinct score thresholds. Higher values indicate better ranking.

training = run.run(seed=11).optical
validation = run.run(seed=12).optical
classifier = fcp.classification.LinearDiscriminant()

candidates = problem.compare_channels(
    classifier=classifier,
    training=training.dataset(),
    validation=validation.dataset(),
)

precision = {channels: scores.average_precision for channels, scores in candidates.items()}
ranking = sorted(precision, key=precision.get, reverse=True)

for channels in ranking:
    scores = candidates[channels]

    print(f"{' + '.join(channels):24} {scores.average_precision:.3f}")

# %%
# Evaluate the selected channels once
# -----------------------------------
# Read the curve from left to right. As the classifier accepts more EVs,
# even a few false positives can reduce the fraction of true EVs among
# accepted particles. This comparison uses ideal optical powers. A hardware
# study would also need to account for noise and missed triggers.

selected = ranking[0]

testing = run.run(seed=13).optical

evaluation = problem.evaluate(
    classifier=classifier,
    training=training.dataset(channels=selected),
    testing=testing.dataset(channels=selected),
)

print("Held-out average precision", round(evaluation.average_precision, 3))

figure = evaluation.plot.precision_recall()
figure.update_traces(mode="lines", line_color="#007F7B", line_width=3)
figure.update_layout(
    template="plotly_white",
    title="Held-out EV detection with " + " + ".join(selected),
    xaxis_title="Fraction of EVs recovered",
    yaxis_title="EV fraction among accepted particles",
    xaxis_range=[0, 1],
    yaxis_range=[0, 1.05],
    xaxis_tickformat=".0%",
    yaxis_tickformat=".0%",
)

figure.show()
