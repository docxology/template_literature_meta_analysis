# Results: Subfield Structure

The subfield taxonomy is defined entirely in configuration; for this instance it spans
{{N_SUBFIELDS}} buckets ({{SUBFIELD_LIST}}). Each record is assigned to the
highest-priority bucket whose keywords it matches, so the distribution reflects the
configured taxonomy rather than a fixed schema. Table 2 (previous section) reports the
counts; the largest bucket is **{{TOP_SUBFIELD}}** ({{TOP_SUBFIELD_PCT}}\%).

## Per-Subfield Characterization

The following scopes describe the bundled classification keywords. The synthetic records exercise these assignments.

- **Clinical Sleep** covers sleep disorders and related clinical studies.

- **Cognition** covers cognitive enhancement, working memory, attention, and
  executive function, including studies in sleep-deprived populations.

- **Pharmacology** covers pharmacokinetics, mechanism of action (dopamine transporter
  inhibition, orexin system interactions), metabolism, and drug interactions.

- **Psychiatry** addresses off-label uses including ADHD, depression, bipolar disorder,
  and schizophrenia — often as an adjunctive therapy targeting fatigue and cognitive
  symptoms.

- **Safety** encompasses adverse effects, abuse potential, dependence, tolerability,
  and rare but serious events such as Stevens-Johnson syndrome.

- **Neuroscience** includes neuroimaging (fMRI, EEG), orexin/hypothalamus studies, and
  preclinical mechanistic work.

Retarget the taxonomy in the project configuration. Subfield assignments also feed
the temporal and citation analyses.
