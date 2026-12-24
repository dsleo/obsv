# Independent review packet: France 2017, 20 weeks

This packet is for a reviewer who did not create the current occurrence labels.
The [day sheet](france-2017-day-review-sheet.csv) is intentionally blind: it
contains dates and phase bins but no existing event labels or counts.

## Review task

For every date from 4 December 2016 through 22 April 2017, search the frozen
source frame and counting policy, list each qualifying occurrence, and record
the sources and search/archive receipts used. Record a zero only after every
required source/query channel for that day has been checked and the reviewer
can defend the zero under the policy. Otherwise leave the count blank and set
\`source_search_complete=false\`.

The current frame includes 140 daily GDELT event archives and WCEP daily/global
context records. The review sheet pre-fills GDELT archive receipt and WCEP
daily-container presence for each date; both are 140/140 in this window. These
are acquisition/container checks, not proof that the underlying news or event
coverage is complete. A proposed 12-outlet French news panel is documented in
[the source panel](../../source-panel.json), but archive access and daily
coverage are **not verified**. Therefore the present packet is review-ready,
not evidence that any date is complete. A reviewer must record source/channel
coverage per day; an empty search result or an empty WCEP/GDELT record set is
not itself a reviewed zero.

Apply the frozen [counting policy](../counting-policy-france-2017-20-week.json):
count atomic source-supported occurrences, deduplicate reports of one act,
split compound reports into separate acts, assign multi-day incidents once to
the first verified date, and do not count polls, recaps, routine local crime,
unrelated foreign news or unverified actor/code coincidences.

## Independent coding and adjudication

1. Freeze this policy and source/query frame before reviewing labels.
2. The independent coder records event date, action, actor(s), event type,
   source evidence, occurrence identity and confidence without access to the
   current canonical ledger.
3. A second coder independently reviews all dates, or at minimum a predeclared
   random sample plus every positive date and every claimed zero date.
4. Only then compare the independent ledger with the current annotations.
   Preserve disagreements and adjudicate them with cited evidence; do not
   silently overwrite either coding pass.
5. Mark the 140-day panel complete only if the per-day source checks meet the
   frozen stopping rule. Keep dates with inaccessible or incomplete sources
   unknown.

The \`second_coder_id\`, second count/zero fields and agreement status in the CSV
are for this separate pass. Same-agent reinspection or a second model pass is
useful quality control but does not satisfy independent review.

## Current limitations

- GDELT archive-date acquisition is continuous, but its event rows are source-
  reported political interactions, not a census of qualifying campaign events.
- The 1,923 candidate-actor clusters have metadata only; article titles/text
  must be retrieved and inspected before they can support event labels.
- WCEP summaries are editorially selected and are not a complete news source.
- No current date can be called a verified zero from the existing annotations.

