# AI context and citations

The application reads the latest acquired version of each PDF linked to the
requested tender. Completed and partially processed versions are eligible.
Missing, unverified, OCR-required or incomplete references generate coverage
warnings. Older versions remain available for historical analyses. Existing
corrigenda are fingerprinted and trigger a warning to confirm their text is
attached and processed. Metadata is passed as a narrow listing projection.
It gives the model context and is not used as a document citation.

Context blocks contain tender ID, document ID, document version and version
number, page, optional section heading, table index, short text and warnings.
Ordering within each document is preserved. Text splits at section headings
and lines before a fallback Unicode-safe window for long lines. Identical
blocks on the same version, page and table are deduplicated. Table rows keep
cell order and explicit separators. Source preparation has a hard database
read limit of 1.5 MB and 1,200 pages per analysis. Subsequent requests stay
within configured batch and run budgets. Omitted pages, unfinished batches
and nonextractable references are reported through the result and UI.

The model selects a source ID and an exact clause. A source ID is resolvable
only within the batch sent to that Agent call. Its backing page belongs to
an acquired version and a logical document linked to the tender, which the
repository establishes before the call. The quote must be present after
Unicode NFC and whitespace normalization. Optional values, scope, conditions
and other factual fields must be standalone text excerpts in the same quote.
Citations persist the validated source reference and supporting excerpt.
Unsupported findings are dropped and counted. Manually annotated expected
clauses are used separately to evaluate semantic support.

Date-only strings are normalized only for ISO dates and explicit
day-month-name-year forms. The raw text is retained, including relative
durations and timezone-less date strings. Comparing comparable GeM calendar
days uses the existing listing time convention and preserves both values
when they disagree. The application does not infer a document timezone.
