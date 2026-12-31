# Glossary

| Term | Meaning |
| --- | --- |
| **Record** | A bibliographic entry. Several records can refer to the same work. |
| **Canonical key** | The first available key in the order DOI, PMID, arXiv, Semantic Scholar, OpenAlex, title digest. |
| **Engine** | A literature adapter. Configuration describes enabled adapters. A retrieval report can document attempts and returns. |
| **Subfield** | One of {{N_SUBFIELDS}} keyword groups ({{SUBFIELD_LIST}}). Records without a match remain unclassified. |
| **Text row** | One nonempty abstract field of an analyzed record, possibly containing a placeholder. |
| **Topic** | A component of the NMF fit to the abstract TF-IDF matrix. |
| **Embedding** | A vector from a separate TF-IDF fit and truncated SVD on the selected abstract fields. |
| **Hypothesis** | One of {{N_HYPOTHESES}} configured claims awaiting evidence review. |
| **Assertion** | A model-generated statement with a direction and confidence. Multiple statements can come from one paper. |
| **Nanopublication** | A representation of an assertion and associated provenance. |
| **CAGR** | Compound annual growth rate between endpoint counts ({{CAGR_PCT}}\% for this series). |

: Terms used in this analysis. {#tbl:glossary}
