# Responsible use

What the AI does here, who decides, where your files go, and what is still missing. This is the author's own check, made
on 31 December 2026. Nobody outside has audited it. It is not a certificate and not legal advice.

## What it is for

A first reading of one product data sheet against one spec section, for someone who knows construction. It is not for
approving anything by itself, and it does not replace the licensed architect or engineer who answers for the approval.

## What the AI does, and what it cannot do

- **AI** reads the files, sorts the clauses, judges each requirement and writes the reasons. A second AI tries to
  disprove the findings.
- **Plain code** checks that every quote is really in the document, compares numbers, and picks the draft outcome from fixed
  rules.
- **A person** decides. The app saves their name, the date and every change they made.
- The AI has no tools. It can only answer, so it cannot send, open, change or delete anything.
- The start page of the demo, the review screen, the upload forms and every letter say that AI was used. The reviewer can
  edit the letter, that line included.

## How often it is wrong

On a public test it let 1 of 20 bad products through, sent back 13 of 16 good ones, and chose the right outcome 53% of the
time. These are single runs. The [README](../README.md#what-it-scores) has all the numbers and
[FAILURES.md](FAILURES.md) the mistakes. Open the evidence before you agree with a finding.

## Where your files go

| | |
| --- | --- |
| **Recorded demo** | No uploads. Your decisions stay in your browser. |
| **The app's own storage** | Files, text, findings, decisions and letters, on the computer or server you run it on. |
| **The AI service** | What the AI has to read: Anthropic, unless you set up OpenAI. How long it is kept there depends on your agreement with them. |
| **LangSmith** | Nothing, unless you switch it on. Then it gets the AI's answers. |

**Delete project** removes the project's files, reviews, decisions, letters and saved progress from the app. A file that another
project also uses stays until that one is deleted too. It cannot reach backups, letters someone downloaded, or what the
services above keep.

Do not upload personal, health or secret information. The tool does not need it and has no special protection for it.

## What is missing

- **No login.** Run it on your own computer, or behind something that has one.
- **Hidden instructions in a PDF have not been tested.** The AI is told to treat documents as data, and made-up quotes are
  refused, but no attack has been tried.
- **No machine-readable mark** on the letters. They say in words that AI was used.
- **The expected answers of the practice set** have not been confirmed by a person.
- **No check for uneven treatment**, for example whether it is stricter with makers it has not heard of.

## Against the known rules and guides

| | Where this project stands |
| --- | --- |
| **HIPAA** | Does not apply. It is for US health providers, insurers and those who handle patient data for them. |
| **EU AI Act, high risk** | Probably not. Reading construction submittals is not in the [list of high-risk uses](https://artificialintelligenceact.eu/annex/3/). Someone who builds on this has to check their own use. |
| **EU AI Act, transparency** | Open. People are told that AI was used. Whether the letters also need a machine-readable mark was not settled. See the [Commission's answers](https://digital-strategy.ec.europa.eu/en/faqs/transparency-obligations-under-article-50-ai-act). |
| **NIST AI Risk Management Framework** | Voluntary, and nobody can be certified against it. Used as a checklist below. |
| **ISO/IEC 42001** | Not certified. It is for organizations and needs an outside audit. |
| **OWASP Top 10 for LLM applications** | Not worked through. The missing login and the untested hidden instructions are known gaps. |

| NIST asks you to | Here | Not done |
| --- | --- | --- |
| **Govern**: say who is responsible | A named person decides every review | No policy, no second person |
| **Map**: know the use and its limits | This page, and "What it does not do" in the README | Nobody in construction has tried it yet |
| **Measure**: test it, and say how | A public benchmark, a practice set, a check on every change | Repeated runs, attacks, uneven treatment |
| **Manage**: act on what you find | Changes that score worse are blocked, mistakes are published | No way for users to report a problem inside the app |
