
## 2026.03.12 - Add module docstring and sort exports

Added package-level docstring. Sorted imports alphabetically and switched to double quotes in `__all__`.

## 2026.04.26 - Re-export problem-set models

Added 15 new public types from [[swanki.models.problem_set]] to the package surface (`CardPlan`, `CardPlanResponse`, `CardSubtype`, `PairingResult`, `ProblemCardBatchResponse`, `ProblemEnumerationResponse`, `ProblemLocation`, `ProblemPairing`, `ProblemPairingResponse`, `ProblemPart`, `ProblemProvenance`, `ProblemSubtype`, `ProblemTag`, `ProblemUnit`, `ProvenanceLog`, `ProvenanceSpan`).

Added 5 more from [[swanki.models.sections]] for the section-classifier layer: `ClassificationResult`, `ContentSection`, `PageLabel`, `SectionKind`, `sections_from_page_labels` (helper).
