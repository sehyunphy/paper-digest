# Daily digest

## Things to do

The digest opens with a to-do list that you fill in by email.

- **Write tasks and progress** in the email opens a message with blanks `1. 2. 3.` and one line per open task. Replying to the digest works too. Use your own words, a percentage, or "done".
- `planner.py` reads those messages about every 15 minutes. Claude files each one as new tasks or as a sub-item under a task, and estimates progress. A percentage you give is kept as it is.
- Each morning unfinished tasks are listed again with their age, and Claude suggests what to do next.
- The list is saved as `todo.json` in the private repository named under `planner:` in `config.yaml`, and shown in the locked research log on the homepage. It is never saved in this public repository or printed in its logs.

Setup: add a repository secret `PLANNER_TOKEN`, a fine-grained GitHub token limited to that private repository with Contents read and write. Without it the section is left out. Messages are read with the same Gmail app password that sends the digest. Only mail to the `+todo` address from your own addresses is used, and the mailbox is never changed. `enabled: false` turns it off.

## Upgrade an existing installation

1. Merge this directory into the **private** digest repository, including all three files under `.github/workflows/`. Keep your own `config.yaml`, `topics.yaml`, `seen.json`, `tracking.json` if present, and `site/data/`. The original research profile and mail routing stay in your configuration. The supplied topic list is a starter. The existing models in your config take precedence. A workflow file placed at the repository root will not run.
2. Keep Issues and Actions enabled. Keep `ANTHROPIC_API_KEY`, `SMTP_USER`, `SMTP_PASSWORD` and `HOMEPAGE_TOKEN` (or `SITE_TOKEN`) in repository secrets. The homepage token needs contents write access to the destination. The default destination is the owner's GitHub Pages repository under `/papers/`. The dashboard is static. Topics, descriptions, translations, paper figures and the digest repository name are visible to visitors with access to that site. Keep sensitive information in the private research profile. Tracking state stays in the private repository.
3. For the separate Jekyll homepage, merge `homepage-updates/_includes/paper-list.html` into the matching homepage include to collapse Korean translations there too. The included arXiv page assumes the default /papers/ path. Preserve any local customizations.
4. Run **Publish homepage** to refresh the keyword editor. Run **Daily digest** once for a real email. The digest is due every day at 09:02 Chicago time. GitHub can delay or drop scheduled runs, so it is retried until noon and also started by **Read to-do messages** when it is late. `last_sent.txt` keeps it to one email a day. Links to new summaries work after the subsequent homepage deployment. Check Actions if the web version does not refresh.
5. From the dashboard, edit keywords, targets and pause states. Select **Save via GitHub**, then **Create**. Only issues from the repository owner are applied. Refresh after publication. An email Add link goes straight to a prefilled issue. Web Add buttons stage edits together. A stale form is rejected rather than overwriting newer changes. Large forms use the clipboard. Do not open competing edits before the previous one finishes.

## Local use

Python 3.12. For a new installation copy config.example.yaml to config.yaml and set a real address and available structured-output models. Copy env.example to .env locally only. Keep credentials out of Git. For local GitHub links, set GITHUB_REPOSITORY and GITHUB_REPOSITORY_OWNER and configure homepage.url.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
python paper_digest.py --dry-run
```

The tests use mocks. A dry run calls the real APIs and may incur model charges. It writes digest_preview.html, digest_preview.json and preview-media locally without sending mail or updating tracking state.

## Reading the digest

- Each keyword has an independent 1–10 target (default 3). The bar measures allocated picks divided by the target. The selected date uses current targets. Pause stops selection through that keyword until resumed. Papers matching other active keywords remain eligible. Search operates within topic categories. The relevance threshold defaults to 7/10. Multi-match papers consume one slot only. Matching order, topic order, search coverage and candidate limits can reduce counts. Existing topic-wide min/max paper limits are superseded. Many active keywords increase model, download and archive costs.
- Ranking uses 60% relevance (normalized to 100), 25% potential research impact and 15% novelty. The last two are model judgments from titles and abstracts, not measured citations. The reference set includes all scored matches for that keyword within the topic over 30 days, including unselected candidates. Top percentage rounds up the share at or above the paper's novelty including ties and itself. Fewer than ten matches suppress the percentage. The plot samples at most 150 peers. Historical v2 days have no retrospective scores.
- Summaries and translations are prepared together. The English email links to the selected Korean summary on the website. When the site is disabled or a translation is missing, the translation link opens Google Translate with the English summary. The browser sends that text only when following the link. If summarization fails, the abstract excerpt is used. A long email with a published dashboard links to the full list and shows only the highest priorities.
- Set digest.figures_per_paper to 1 or 2. Caption overlap with the title prioritizes arXiv HTML figures. A PDF crop above an early numbered caption is the fallback and may include surrounding content. Unsupported formats, network limits, papers without figures or the download time budget can leave only a PDF link. Images use inline MIME attachments in email. Check image permissions before publishing publicly.
- Publication news reports newly observed arXiv journal references, not verified dates. The first run can surface old references from the archive or retained sent IDs. The oldest unchecked 300 IDs are polled per run. Papers without a reference may never appear. Existing journal references at first recommendation are skipped. Preserve tracking.json to avoid duplicate notices.

## Fellowships

- The email shows the next eight deadlines on a 12-month bar that starts today. `site/data/private-links/fellowships.md` has the full timeline, requirements, recommendation letters and edit links. Both are rebuilt by every digest run.
- To add one, open **Issues > New issue > Add a fellowship** and enter site addresses or keywords, one per line. An address is read once for its deadline, eligibility and letters. A keyword is searched immediately and then weekly. Only issues from the repository owner are applied. You can also edit `fellowships.yaml`.
- Every run fetches each official page. Claude reads a page only when its deadline or eligibility text changed, at most 8 pages a day and each page at most every 3 days. A date is marked confirmed only when the page contains the quoted date. Dates marked (est.) are projected from the previous cycle. Requirements are not rewritten automatically, so check the official page before applying.
- Some sites block automated reading. Those entries say they cannot be checked automatically and keep their last known date. Set a deadline by hand with Set deadline.
- Page reads and searches use `claude.summary_model` and are billed to your API key. Web search has its own charge. Remove keywords to lower the cost.
- `fellowships.yaml` and the timeline page are visible to anyone who can see this repository.
