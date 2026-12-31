# Practice case format

One group folder per spec section. Everything a labeler writes is YAML. PDFs are never committed: they are
downloaded to the cache folder and recorded by URL and SHA-256.

```
<group>/
  project.yaml
  section.yaml
  cases/<case-id>.yaml        # four files, one per outcome
```

## project.yaml

```yaml
id: austin-library            # short, lowercase, hyphens
name: "Full project name as printed in the manual"
publisher: "City of ..."      # who put it on the public web
documents:
  spec:     {url: "https://...", sha256: "...", pages: 812}
  drawings: {url: "https://...", sha256: "...", pages: 64}   # leave this line out if there is no public drawing set
```

## section.yaml

The hand made requirement list, used to measure requirement recall.

```yaml
project: austin-library
section: "09 51 23"
title: "Acoustical Tile Ceilings"
start_page: 402               # 1-based PDF page, not the printed page number
end_page: 409
requirements:                 # every PRODUCT requirement in the section (normally Part 2, plus Part 1 where it
  - clause: "2.03.A.1"        # constrains the product, such as a warranty length or a certification).
    requirement: "noise reduction coefficient"
    value: "NRC 0.70 or more" # the required value in a few words
    measurable: true          # true when a data sheet could prove or disprove it
```

Leave out installation steps (Part 3), administrative steps, and duties of the contractor.

## cases/<case-id>.yaml

```yaml
id: austin-ceiling-approved         # <project>-<product word>-<approved|noted|resubmit|rejected>
project: austin-library
section: "09 51 23"
product: "Armstrong Ultima 1912"    # the exact model being submitted
named_product: true                 # only when a schedule or the drawings name this exact model. Say where. An input, not an answer
submittal: {url: "https://...", sha256: "...", pages: 4}
expected_outcome: approved          # approved | approved_as_noted | revise_and_resubmit | rejected
reviewed_by_human: false            # true once a person has opened both PDFs and agrees with this file
why: "One or two sentences."
expected_findings:                  # only items an engineer must act on. Empty for approved.
  - clause: "2.03.A.1"              # exact clause path, built from the printed numbering
    status: NOT_MET                 # NOT_MET | CANNOT_VERIFY | MET_WITH_NOTE
    requirement: "noise reduction coefficient"
    spec_page: 404                  # 1-based PDF page
    spec_quote: "NRC: Not less than 0.70"      # copied exactly from the PDF text
    submittal_page: 2               # null when the point is that the sheet is silent
    submittal_quote: "NRC 0.55"     # null when silent
    keywords: ["nrc", "0.55", "0.70"]          # 3 to 7 lowercase words a correct finding would contain
    note: "0.55 is below the required 0.70."
```

## Outcome rules

- `rejected`: the product clearly fails a measurable requirement, or is the wrong product type.
- `revise_and_resubmit`: the product looks right, but required data is missing, or the wrong document was sent.
  Expected findings are the important CANNOT_VERIFY items (one to five of them).
- `approved_as_noted`: a different manufacturer's product meets every measurable requirement. The expected finding is
  the manufacturer or substitution clause, status MET_WITH_NOTE. If the spec forbids substitutions outright, that is
  NOT_MET and the case is a rejection, so choose another product.
- `approved`: the specified (basis of design or listed) product, with a data sheet that shows every important
  measurable requirement. No findings.

## Clause paths

Join the article number and each printed level with dots and drop trailing punctuation: article `2.3`, paragraph
`B.`, subparagraph `4.`, item `a.` becomes `2.3.B.4.a`. Keep the article number as printed (`2.3` or `2.03`).
