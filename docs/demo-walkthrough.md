# Demo walkthrough

About five minutes. Start the app as described in the [README](../README.md), including `doceval seed`, and
run the local benchmark once so there are results to show.

1. **Overview.** Every figure comes from stored runs. Point out the failure distribution: the project is
   about finding out why answers fail.

2. **Ask.** Ask *"What was the median monthly rent payment in 2023?"* and open the citation. The PDF opens at
   the cited page with the sentence highlighted.

3. **Ask something the documents do not answer**, such as *"What is Tier 5 of the CSF 2.0 called?"* A good
   configuration declines. The offline baseline sometimes gets this wrong, which leads into measuring it.

4. **Retrieval.** Compare all four strategies on *"What does the Generative AI Profile call the production of
   confidently stated but false content?"* The PDF's text layer spells the answer "Confabulaton", so keyword
   search struggles.

5. **Datasets.** Open a case and show its quote and page. *Source checked* means software found the quote.
   *Human reviewed* needs a person's name.

6. **Experiments.** Open the strategy comparison. Look at the difference table before the averages: with 44
   questions, most differences between strategies are inconclusive, and the page says so.

7. **Failures.** Filter by *Retrieval miss* and open one. The expected page, the retrieved passages and the
   answer are side by side. Change the classification and add a note; the counts update.

8. **MCP.** In an MCP client, ask it to search the documents. It uses the same services as the web app.

## Questions worth expecting

- **Why is there no approximate vector index?** It would hide its own recall loss inside the results. See
  [engineering decisions](engineering-decisions.md).
- **Can the scores be trusted?** They are deterministic and the exported JSON recomputes them. The dataset is
  small and still needs human review. See the [benchmark report](benchmark-report.md).
- **What stops a public visitor spending money?** Paid models need the admin key, and the server enforces
  daily and per-experiment limits.
