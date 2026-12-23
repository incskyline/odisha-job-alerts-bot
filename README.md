# Job Alert Bot (free, runs on GitHub)

Posts fresh job alerts to your Telegram channel 3 times a day
(8:05 AM, 1:05 PM, 7:05 PM IST), grouped into categories:

🏛️ Odisha Govt Jobs · 🇮🇳 Central Govt Jobs · 🏦 Bank Jobs · 💼 Private Jobs · 📝 Results & Admit Cards

Each alert is a headline that links to the original source. Duplicates
(the same job reported by several sites) are posted only once.

**Cost: ₹0.** It uses Telegram's free Bot API and GitHub Actions'
free scheduled runs. You don't need a server.

---

## Setup (about 10 minutes)

### 1. Create the bot
1. In Telegram, open **@BotFather** and send `/newbot`.
2. Choose a name and a username ending in `bot`.
3. Copy the **token** it gives you (looks like `123456:ABC-xyz...`).

### 2. Add the bot to your channel
Open your channel → Administrators → Add Admin → search your bot →
give it **Post Messages** permission.

### 3. Put the code on GitHub
1. Create a new **private** repository on github.com.
2. Upload every file from this folder, **including the hidden
   `.github/workflows/job-alerts.yml`** file. (From a PC, drag the
   folder onto the "upload files" page. Or use `git push`.)

### 4. Add your secrets
Repo → **Settings → Secrets and variables → Actions → New repository secret**:

| Name | Value |
|---|---|
| `BOT_TOKEN` | token from BotFather |
| `CHANNEL_ID` | `@YourChannelUsername` (for a private channel, use its numeric id like `-100123...`) |
| `ADZUNA_APP_ID` | *optional* – see below |
| `ADZUNA_APP_KEY` | *optional* |

### 5. Allow the bot to save its history
Repo → **Settings → Actions → General → Workflow permissions** →
select **Read and write permissions** → Save.

### 6. Test it
Repo → **Actions** tab → **Job Alerts** → **Run workflow**.
In about a minute, posts should appear in your channel. After that it
runs on its own every day.

---

## Customize

Everything is in **`config.py`**:

- `CHANNEL_FOOTER` – change `@YourChannelName` to your channel.
- `queries` – the search terms for each category. Add things like
  `"Odisha Junior Teacher recruitment"` or `"NHM Odisha recruitment"`.
- `MAX_PER_CATEGORY` – how many alerts each category posts per run.
- To change the posting times, edit the `cron` lines in
  `.github/workflows/job-alerts.yml` (the times are in UTC: IST minus 5:30).

## Better private-job alerts (optional, free)
Sign up at **developer.adzuna.com** and create an app. You'll get an
App ID and an App Key. Add them as the two `ADZUNA_` secrets. The
Private Jobs category will then also list real job openings from
companies in Bhubaneswar and Odisha. Without the keys, the bot still
works using news searches.

## Test on your PC (optional)
```
pip install -r requirements.txt
DRY_RUN=1 python bot.py        # prints the posts instead of sending them
```

## Android app feed and notifications

After posting to Telegram, each run also:
- publishes `feed.json` (newest 300 jobs) and `privacy.html` to Cloudflare Pages
- sends up to `MAX_PUSH_PER_RUN` app notifications through Firebase

Extra secrets (same place as `BOT_TOKEN`). Until they exist, these steps are skipped:

| Name | Value |
|---|---|
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare dashboard → account menu (⋮) → Copy account ID |
| `CLOUDFLARE_API_TOKEN` | Cloudflare API token with only the *Cloudflare Pages: Edit* permission |
| `FCM_SERVICE_ACCOUNT_JSON` | full text of the Firebase service account key file |

To test them without posting anything: **Actions → Job Alerts → Run workflow**,
tick **Test the app feed and Firebase key only**.

Unit tests: `python -m unittest discover -s tests`

## Notes
- A free private repo includes 2,000 Actions minutes a month. This bot
  uses about 30 a month.
- GitHub pauses scheduled jobs in repos with no activity for 60 days.
  The bot commits `posted.json` on each run, which keeps the repo active.
- Links point to the original publishers, so you aren't reposting
  anyone's content.
