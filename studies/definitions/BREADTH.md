# Follow-up · Three rows or ten?

The five primary arms are frozen. The first audit showed that 20 out of 96 search attempts never got their intended candidate. A reranking check on those same queries found a ceiling of 90/96 with up to ten results. We chose ten after seeing this ceiling. This secondary analysis uses the same tasks. It is exploratory, with no holdout.

Keep each query, model, order, language, final answer format, eligibility rule and 144-token limit. Ask the same in-memory FastMCP Search for up to ten declarations. Verify that the original candidates are an exact prefix. For changed slates replay only the selection turn, updating “three” to “ten” in the instructions. For identical slates reuse the original answer. Never consult a reference answer to reroute a task. The fixed Python template calls only a recording stub.

Count newly visible targets, gains, losses, final matches, all model tokens and mean tokens per match. Count the original query as part of each two-turn workflow, once. Discard cached-prefix statistics on this mixed replay, because the selection turns run separately. No new API or production request. Compare to search only, and keep the result separate from the primary experiment.
