# What it still gets wrong

From one run of each set on 27 December 2026, on the code in this repository. Nothing was changed after seeing these
results. All misses are listed in [results](../results) and on the Scores screen.

## It approved one submittal that should have gone back

A door hinge from AEC-Bench (`hard-rr-hardware`). The one-page sheet left 17 of 26 points open: the finish, the size, the
pin material, the number of hinges. The tool judged each of them minor, and its rules have no step that adds small gaps
up. So nothing held up the approval.

The draft does say "No requirement fails. 17 smaller points could not be confirmed from this submittal", and a person has
to confirm it. That is a safety net, not a fix. The plain agent sent this one back.

**What would help:** a rule that sends a submittal back when most of its requirements could not be confirmed. It is not in
the code yet. The case comes from the benchmark, and a rule made to fit it would make the benchmark score worthless. It has
to be tuned on the practice set, with new cases of this kind.

## It objects to most good products

On AEC-Bench, 16 of the 36 products are acceptable. The tool approved 3 of them and sent 13 back. The plain agent did no
better: 2 approved, 14 sent back. On the practice set the tool passes 6 of 10.

Two habits cause most of this:

- **It reads clauses to the letter.** A spec written around one brand describes that brand's parts. Another maker's heater,
  with a stainless steel exchanger, fails on "straight copper finned tubes".
- **It wants every value on the sheet.** Long sections ask for things a data sheet never states. One missing key rating is
  enough to send a product back.

## The six practice misses

| Case | Should be | Tool said | Why |
| --- | --- | --- | --- |
| Water heater, Lochinvar | Approved | Revise and resubmit | The spec asks for ASME Section VIII. The sheet shows the HLW stamp, which belongs to Section IV. |
| Water heater, A. O. Smith | Approved as noted | Rejected | A stainless steel exchanger, where the spec describes copper tubes. |
| Water heater, Laars | Revise and resubmit | Rejected | It took a different ignition and burner design as failures, not as open questions. |
| Light fixture, NICOR | Approved as noted | Rejected | A polystyrene diffuser, where the spec asks for acrylic. |
| Lavatory, American Standard | Approved as noted | Revise and resubmit | 21-1/4 x 18-1/4 in., where the spec says nominal 20 x 18 in. |
| Roof membrane, IKO | Approved as noted | Approved | It saw that the maker is not on the list, but raised it as a small gap and not as a note. |

No person has confirmed the practice labels yet. In some of these the tool may be right and the label wrong.
