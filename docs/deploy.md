# Deploying Embr

How Embr runs online, how a change goes live, and what to do when something goes wrong. Written for anyone working on the code, including people new to cloud hosting.

- [What runs where](#what-runs-where)
- [How a change goes live](#how-a-change-goes-live)
- [Deploy the API by hand](#deploy-the-api-by-hand)
- [Roll back the API](#roll-back-the-api)
- [See the API's logs](#see-the-apis-logs)
- [Change a setting](#change-a-setting)
- [Change Neon's password](#change-neons-password)
- [Loading the library](#loading-the-library)
- [Ask Embr's keys](#ask-embrs-keys)
- [The daily news job](#the-daily-news-job)
- [Costs and limits](#costs-and-limits)
- [Build it all again from nothing](#build-it-all-again-from-nothing)
- [Problems we have hit](#problems-we-have-hit)

---

## What runs where

```
Browser → Website (Vercel) → API (Google Cloud Run) → Database (Neon)
                ↑                    ↑
             Clerk (sign-in, checked by the API on every account request)
```

| Piece | Where it runs | Address | Set up by |
| --- | --- | --- | --- |
| Website (`apps/web`) | Vercel, project `embr` | https://embr-lovat.vercel.app | Vercel's dashboard |
| API (`apps/api`) | Google Cloud Run, service `embr-api`, region `us-east4` (N. Virginia) | https://embr-api-ofe5jagaaq-uk.a.run.app | Terraform (`infra/`) |
| Database | Neon, project `lucky-recipe-73407544`, branch `production` (AWS US East 1) | in Google Secret Manager, never in code | Neon's dashboard |
| Daily news job (`apps/api`, `embr_api.news.collect`) | Google Cloud Run job `embr-collect`, started by Cloud Scheduler `embr-collect-daily` at 6 a.m. Toronto time | none (it isn't called from outside) | Terraform (`infra/collect.tf`) |
| API images | Google Artifact Registry, repository `embr` | `us-east4-docker.pkg.dev/grand-magpie-515906-i0/embr/api` | Terraform |

The website only knows the API's address (`NEXT_PUBLIC_API_URL` in Vercel). Only the API knows the database's address. Browsers never see the database.

Ask Embr's chat also calls Anthropic (Claude) and Voyage AI, and sends numbers-only traces to Langfuse. See [Ask Embr's keys](#ask-embrs-keys).

Google Cloud project: `grand-magpie-515906-i0`. None of the names and addresses on this page are secret.

---

## How a change goes live

1. Merge a pull request into `main`.
2. **Website:** Vercel builds `main` within about a minute, but keeps it back until the API deploy below has passed (Vercel's **Deployment Checks**, waiting for the check `Vercel - embr: api-deployed`), so the website never goes live before the API it needs. If a build is ever stuck waiting: Vercel → **Deployments** → that build → **Force Promote**.
3. **API:** when CI passes on `main`, `.github/workflows/deploy.yml` runs:

| Step | What it does | Why |
| --- | --- | --- |
| Log in to Google | Swaps GitHub's signed token for a Google login that lasts about an hour | No Google password or key is stored in GitHub (`infra/github.tf`) |
| Build the image | Packs `apps/api` into a Docker image, labelled with the commit's ID | Cloud Run runs images; the label shows which code is live |
| Push it | Uploads the image to Artifact Registry | Cloud Run can only pull images from there |
| Migrate | Runs `alembic upgrade head` on Neon, from the new image | The database is updated before new code needs it. Safe to repeat |
| Deploy | Points Cloud Run at the new image | Only the image changes; Terraform's settings stay |
| News job | Points the daily news job at the same new image | The job runs the API's code. Skipped, with a warning, until `terraform apply` has made the job |
| Check | Calls `/v1/health/ready` and fails unless it answers 200 for production | `/ready` answers 503 when the database is down, so a deploy that can't reach Neon fails |

Watch it in the repo's **Actions** tab. To run it without a new commit: **Actions → Deploy API → Run workflow** (only works on `main`).

If a new version fails to start, Cloud Run keeps sending all traffic to the last working version, so a bad deploy can't take the API down.

---

## Deploy the API by hand

Only needed if the workflow can't run. Open Docker Desktop, then from the repo root in PowerShell:

```
gcloud auth configure-docker us-east4-docker.pkg.dev   # first time only: lets Docker upload to Google
$tag = git rev-parse HEAD
docker build --tag "us-east4-docker.pkg.dev/grand-magpie-515906-i0/embr/api:$tag" apps/api
docker push "us-east4-docker.pkg.dev/grand-magpie-515906-i0/embr/api:$tag"
gcloud run services update embr-api --image "us-east4-docker.pkg.dev/grand-magpie-515906-i0/embr/api:$tag" --region us-east4
```

If the change adds a migration, run it on Neon first (from `apps/api`): `uv run --env-file .env.production alembic upgrade head`.

Then open https://embr-api-ofe5jagaaq-uk.a.run.app/v1/health/ready. It should say `"status":"ok"` and `"database":"connected"`.

---

## Roll back the API

Every deploy makes a new **revision** (a saved version). Old ones stay, so going back is instant and nothing is rebuilt.

```
# List versions, newest first
gcloud run revisions list --service embr-api --region us-east4

# Send all traffic to an older one
gcloud run services update-traffic embr-api --region us-east4 --to-revisions=embr-api-00003-spx=100

# Once fixed: let new deploys get traffic again
gcloud run services update-traffic embr-api --region us-east4 --to-latest
```

While traffic is pinned to an old revision, new deploys don't receive any traffic, so remember `--to-latest`.

Rolling back the code does not undo database migrations. Write migrations so the previous version of the API still works with them (for example, add a column first, and remove the old one in a later release).

To roll back the website: Vercel → **Deployments** → an older Production deployment → **⋯** → **Promote to Production**.

---

## See the API's logs

Every request (with its status and how long it took) and anything the API prints. Kept 30 days, free.

- **Browser:** Google Cloud console → **Cloud Run** → **embr-api** → **Logs**.
- **Terminal:**

  ```
  gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="embr-api"' --freshness=1d --limit=20 --format="table(timestamp,httpRequest.requestMethod,httpRequest.status,httpRequest.requestUrl,httpRequest.latency)"
  ```

Status **200**: worked. **401**: no sign-in token, or a bad one. **5xx**: the API failed; open the entry for the error.

---

## Uptime alerts

Google calls `/v1/health/live` every 15 minutes from each of 3 places in the US, so about every 5 minutes in all (`infra/monitoring.tf`). When more than one place finds it failing, Google emails the address in `infra/terraform.tfvars`, and emails again once it's working.

- **What failing means:** no answer within 30 seconds, or anything but 200. `/live` answers 200 whenever the API is running, so a failure means the API itself is down.
- **When the email comes:** check the API's logs (above) and whether a deploy just ran (Actions tab). The alert closes by itself once checks pass again.
- **See the checks:** Google Cloud console → **Monitoring** → **Uptime checks** → **Embr API is running**.
- **Change the email:** edit `infra/terraform.tfvars` (git ignores it, so the address stays out of the public repo; `terraform.tfvars.example` shows the format), then `terraform apply` in `infra/`.
- **Why `/live` and not `/ready`:** `/ready` asks Neon's database, and each question keeps Neon awake for 5 more minutes. With a call about every 5 minutes, Neon almost never slept and used all 100 of its free compute-hours a month by 18 December 2026; Neon then switches the database off until the next month. `/live` never touches the database.
- **Who checks the database instead:** every deploy calls `/ready` and fails if the database doesn't answer, and the daily news job emails when a run fails, which it does when it can't reach the database. To check by hand, open `/v1/health/ready` (above); Neon's console shows how many compute-hours this month has used.

---

## Change a setting

The API's settings (Clerk's address, the allowed websites, memory, how many copies) live in `infra/`. Change them there, never in the Google Cloud console, or Terraform will undo the change next time.

From `infra/`:

```
terraform plan    # preview: lists what would change, changes nothing
terraform apply   # makes the change, after you type yes
```

Common ones:

- **Allow another website** (for example a new domain): add it to `cors_origins` in `infra/variables.tf`.
- **No more cold starts** (once there are real users): set `min_instance_count = 1` in `infra/run.tf`. This costs money: one copy always running.

Website settings live in Vercel → **Settings → Environment Variables**. `NEXT_PUBLIC_` values are copied into the website when it is built, so after changing one, redeploy the newest Production deployment from `main`, with **Use existing Build Cache** unticked.

---

## Change Neon's password

1. Reset the password in Neon and copy the new connection address.
2. Google Cloud console → **Secret Manager** → **embr-database-url** → **New version** → paste it → **Add new version**.
3. Cloud Run reads the secret when a copy of the API starts, so start fresh copies: **Actions → Deploy API → Run workflow** (or deploy by hand).
4. Check `/v1/health/ready` says `"database":"connected"`.
5. Update `apps/api/.env.production` on your laptop.

---

## Loading the library

Ask Embr answers from a library of trusted guide pages (NIAMS and MedlinePlus, listed in `apps/api/src/embr_api/library/pages.py`). A command reads each page, cuts it into pieces, turns them into numbers with Voyage AI, and saves them in the `library_documents` and `library_chunks` tables.

**When to run it:**

- Once after the deploy that applies migration `0004` (the library tables).
- Whenever `pages.py` changes (a page added or removed), or the embedding model changes.
- Now and then, to pick up changes the sites have made to their pages.

**Online (Neon):** first add `EMBR_VOYAGE_API_KEY=<key>` to `apps/api/.env.production` yourself (never paste the key anywhere else). Then, in `apps/api`:

```
uv run --env-file .env.production python -m embr_api.library.load_guides
```

**Locally:** the same command without `--env-file .env.production` (the key goes in `apps/api/.env`).

**What it prints:** which database it's loading (`local` or `online`, never the address), one line per page (`Added`, `Updated`, `Unchanged` or `Failed` with the reason), how many pages it removed, and the Voyage tokens used. It ends with exit code 0, or 1 if a page failed.

**Safe to repeat:** unchanged pages are skipped and cost nothing. A page that can't be downloaded or read (fewer than 100 words usually means the site changed its layout) is reported, and its stored copy is kept. Pages dropped from the list are only removed when every listed page loaded, so a network hiccup never empties the library.

**If it says `Voyage answered 429`:** Voyage is limiting requests. Without a payment method on the Voyage account the limit is 3 requests and 10,000 tokens a minute; run the command again a minute later (finished pages are skipped), or add a payment method in Voyage's billing page.

---

## Ask Embr's keys

Ask Embr's chat (`POST /v1/chat`) needs three keys, each in its own box in Google Secret Manager:

| Box | Key | What it's for |
| --- | --- | --- |
| `embr-anthropic-api-key` | Anthropic's | Claude runs the safety check and writes the answers |
| `embr-voyage-api-key` | Voyage AI's | Turns each question into numbers for the library search |
| `embr-langfuse-secret-key` | Langfuse's secret key | Numbers-only traces: time, tokens and cost for each question, never what was said |

Terraform makes the boxes with a placeholder. The real keys are added by hand, so they never appear in this repo, in Terraform's state or in chat.

**Until the keys are in,** the chat answers every question with `ai_unavailable` ("isn't answering right now") and tracing stays off. Nothing else breaks. Each question still counts toward the person's 30 a day.

**Setting it up (once):**

1. **Anthropic:** in the Claude Console, buy $5 of credits, set a monthly spend limit (for example $10), and create an API key named `embr-api`.
2. **Voyage:** the same key used for [loading the library](#loading-the-library).
3. **Langfuse:** in Langfuse Cloud (US region), create a project named `embr`, then create an API key pair in the project's settings. Note its secret key (`sk-lf-...`) and the project's ID.
4. **Make the boxes:** from `infra/`, `terraform plan` (it lists 3 boxes, 3 placeholders, 3 read permissions for the API, and the API's new settings), then `terraform apply`.
5. **Add each key:** Google Cloud console → **Secret Manager** → `embr-anthropic-api-key` → **New version** → paste the key → **Add new version**. The same for `embr-voyage-api-key` and `embr-langfuse-secret-key`. Never paste a key anywhere else.
6. **Turn tracing on:** add `langfuse_project_id = "<the project's ID>"` to `infra/terraform.tfvars` (git ignores it; the ID isn't secret), then `terraform apply` again. Empty keeps tracing off.
7. **Start fresh copies:** Cloud Run reads the keys when a copy of the API starts, so the next cold start picks them up. For right away: **Actions → Deploy API → Run workflow**.
8. **Check it:** open the live API's `/docs`, click **Authorize**, and paste a sign-in token (on the live website, signed in, run `await window.Clerk.session.getToken()` in the browser console). Then send one question to `POST /v1/chat`. The reply should stream `remaining`, the answer's `text`, `sources` and `done`. In Langfuse, a trace named `chat` should appear within a minute.

**Changing a key** (for example after a leak): add a new version in Secret Manager, start fresh copies (step 7), then disable the old version.

**On your laptop:** the same three settings go in `apps/api/.env` (see `.env.example`). To try the chat for free with no keys, put `EMBR_AI_MODE=fake` in `apps/api/.env` and save the test page (and a test news item for people with OA) once, from `apps/api`:

```
uv run python -m embr_api.chat.fake_library
```

Fake mode answers from that one made-up page with canned replies ("dose" gets the medical reply, "weather" the off-topic one). It is refused when `EMBR_ENVIRONMENT=production`, so it can never run online.

---

## The daily news job

Every morning at 6 (Toronto time) Cloud Scheduler starts the Cloud Run job `embr-collect`. It lists new papers from PubMed's search API and new stories from two news feeds (ScienceDaily and CreakyJoints), searches each topic on the trusted sites with Claude's web search, skips addresses it has read before, reads each new item (PubMed's abstracts as they come, other pages after downloading them), and saves it, kept or dropped, for the "New for you" cards. The topics and sites are in `apps/api/src/embr_api/news/sources.py`, the feeds in `news/feeds.py` and the PubMed searches in `news/pubmed.py`. It tells every site it is `EmbrNewsBot`, and never gets around a site that refuses programs. Each run is one row in the `collection_runs` table, with what it found, kept and dropped, what it cost, and why it stopped early if it did.

- **Run it now:** `gcloud run jobs execute embr-collect --region us-east4 --wait`
- **Logs:** Google Cloud console → **Cloud Run** → **Jobs** → `embr-collect` → **Logs**, or `gcloud logging read 'resource.type="cloud_run_job" AND resource.labels.job_name="embr-collect"' --limit 50 --freshness 1d`. They say counts and kinds of failure only, never what a page says.
- **When it fails:** a run that couldn't search any topic, or couldn't reach the database, fails, is tried once more, and then emails Ryan ("Embr's daily news job failed"). Some pages being skipped doesn't count as failing.
- **Pause it:** `gcloud scheduler jobs pause embr-collect-daily --location us-east4` (and `resume` to start again). The cards keep showing what's already saved, for up to 14 days.
- **Cost:** the job stops itself once a run has cost 50 cents of Claude (`EMBR_NEWS_RUN_COST_LIMIT`); a normal run is about 20 cents, so about $6 a month, almost all of it web searches ($10 US per 1,000 on top of tokens). PubMed and the feeds are free. The job's own running time is inside Cloud Run's free tier.
- **Setting it up (once):** after the pull request that adds it is merged, from `infra/`: `terraform plan` (it lists the job, its identity and the scheduler's, their permissions, the scheduler, the alert and the Cloud Scheduler switch), then `terraform apply`. The job starts on the image the API runs then, and every later deploy updates it. It needs the real Anthropic key in Secret Manager, like the chat. Put the contact email for PubMed in `infra/terraform.tfvars` as `ncbi_email = "..."` first (private, so only there).
- **On your laptop:** `uv run python -m embr_api.news.collect` from `apps/api` (needs `EMBR_ANTHROPIC_API_KEY` in `apps/api/.env`, and `EMBR_NCBI_EMAIL` for PubMed's contact email; costs real money), or `EMBR_AI_MODE=fake` for a free run with made-up pages.
- **The agent (step 3), off by default:** with `EMBR_NEWS_AGENT=on`, an agent version of the job runs right after the fixed one: Haiku picks its own web searches and PubMed searches, reads the feeds, and saves what it picks in `agent_news_items`, which no one sees (it's only compared with the fixed job; see `docs/benchmark.md`). It logs its own `collection_runs` row (kind `agent`) and stops at 15 web searches, 40 steps or 30 cents. It never fails the job. Online, switch it with `news_agent = "on"` or `"off"` in `infra/terraform.tfvars`, then `terraform apply`; on your laptop, `EMBR_NEWS_AGENT=on` in `apps/api/.env` (or before the command).

---

## Costs and limits

- **Cloud Run:** free up to 2 million requests and 180,000 vCPU-seconds a month. Scales to 0 copies when unused, at most 2.
- **Cold start:** the first request after a quiet spell starts the API (about 4 seconds); after that, `/v1/me` answers in about 25 ms.
- **Artifact Registry:** keeps the newest 5 images and deletes older ones, to stay inside the free 0.5 GB.
- **Uptime check and alert:** the checks are free (about 8,600 a month; 1 million are free). The alert rule is about $0.10 US a month, plus a little for the data it reads.
- **Budget alert:** $5 CAD a month (Google Cloud → Billing → Budgets & alerts). It warns by email; it doesn't stop anything.
- **Voyage AI** (the library's embeddings): the first 200 million tokens are free, then $0.06 US per million for `voyage-4`. Loading all 10 guide pages uses about 11,000 tokens; each chat question uses a few dozen.
- **Claude (Anthropic):** Ask Embr uses Haiku 5.5, at $0.10 US per million tokens in and $0.50 per million out. A question is two calls (the safety check and the answer), roughly 3,000 tokens in and a few hundred out: a small fraction of a cent. Each person can ask 30 questions in any 24 hours. The monthly spend limit is set in the Claude Console.
- **Daily news job:** at most 50 cents a run, usually about 20 (see [The daily news job](#the-daily-news-job)). With the agent on, up to 30 cents more a run. The scheduler is free, and its failure alert is about $0.10 US a month.
- **Langfuse:** each question sends one trace of 2 to 4 steps, on Langfuse Cloud's free plan.
- **Free trial credits** end 2027-02-24. Upgrade to a paid billing account before then, or Google switches the API off.

---

## Build it all again from nothing

For a new Google Cloud project, or if everything was deleted. You need the `gcloud` CLI and Terraform installed.

1. `gcloud init` (sign in, pick the project), then `gcloud auth application-default login` (lets Terraform act as you; tick every permission on Google's page).
2. Make the bucket for Terraform's state (change the name if the project ID changes, here and in `infra/versions.tf`):

   ```
   gcloud storage buckets create gs://grand-magpie-515906-i0-tfstate --location=us-east4 --uniform-bucket-level-access
   gcloud storage buckets update gs://grand-magpie-515906-i0-tfstate --versioning
   ```

3. If the project ID changed, update `project_id` in `infra/variables.tf` and the addresses in `.github/workflows/deploy.yml`.
4. From `infra/`: `terraform init`, then `terraform apply`. It prints the API's address.
5. Put Neon's address in Secret Manager (see [Change Neon's password](#change-neons-password), step 2).
6. Deploy the API by hand once (see above).
7. Set `NEXT_PUBLIC_API_URL` in Vercel to the new address and redeploy the website.

---

## Problems we have hit

- **"Error code 7: The service has encountered an internal error"** on the first `terraform apply`: Google was still switching services on. Run `terraform apply` again a few minutes later.
- **`docker build` says `path "apps/api" not found`:** run it from the repo root, not from `infra/`.
- **The live site doesn't call the API after setting `NEXT_PUBLIC_API_URL`:** the website was built before the setting existed. Redeploy Production from `main` with the build cache unticked.
- **Redeploy shows a `feature/...` branch:** pick a deployment from `main`. Redeploying a branch's build to Production puts that branch live before its pull request.
