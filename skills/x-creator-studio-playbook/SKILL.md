---
name: x-creator-studio-playbook
description: Use when auditing an X (Twitter) account, planning organic X growth toward X Original Content Rewards monetization, using X Creator Studio analytics/monetization tools, or designing ToS-safe daily posting and early-reply workflows. Skip when asked to auto-post, run engagement bots, or scrape X.
license: MIT
metadata:
  author: "rahmanef"
  version: "0.1.0-experimental.1"
  channel: "experimental"
  status: "experimental-adapted"
  field: "x-growth"
---

# X Creator Studio & Creator Academy Playbook

Run a ToS-safe, data-backed audit and daily growth operating loop for any X creator or builder account using **X Creator Studio** (`studio.x.com` + `x.com` Creator Studio hub), **X Creator Academy** best practices, and **X Original Content Rewards** rules (effective 7 Sep 2026).

## Inputs

Collect or confirm before starting:
- Target X handle, subscription tier (must be **Premium, Premium+, or Premium Business** — Basic is ineligible for payouts), and creator country (must be in X's 118 eligible countries).
- Niche / content pillars (85–90% non-hard-sell educational/build-in-public content, <=15% soft product showcase).
- Creator voice guidelines and local timezone.
- Available access: read-only X API / MCP connector and/or signed-in browser session on `https://studio.x.com`.

## Pre-Flight ToS & Read-Only Guardrails

1. **Human-in-the-loop only:** Never auto-post, run keyword auto-reply bots, auto-like, bulk follow/unfollow, or send unsolicited DMs. Under X Original Content Rewards, content created or published by automated means earns **$0** and risks account suspension.
2. **No engagement bait or payout coaching:** Never ask for likes, reposts, follows, or "bookmark this" CTAs, and avoid posts focused solely on X monetization coaching (ineligible for payouts).
3. **Originality gate:** Every post must contain original writing, video, code, or first-hand commentary. Never repost others' clips or compilations without substantial original perspective.
4. **Respect API rate limits:** Treat API posting endpoints as capped (e.g., 20 posts/24h per user on standard connectors). Prefer `studio.x.com` Media Library & Scheduled Posts for native MP4 video and scheduled originals.

## Step 1: Creator Studio & API Audit (Read-Only)

Gather two complementary snapshots — neither source alone has everything:
1. **Via Read-Only API / Profile Check:**
   - Total followers, **verified followers** (`verified_followers_count`), active followers, following count, and lifetime posts.
   - Last 24h and last 50 non-repost items split cleanly into **Original Posts** vs. **Replies** (impressions, likes, replies, reposts, engagement rate).
2. **Via X Creator Studio Web UI (`https://studio.x.com` & `x.com` Creator Studio):**
   - **Analytics:** Follower growth curve, profile clicks, video watch time/retention, and CSV export.
   - **Monetization Meter:** Exact **90-day Home Timeline impressions from verified users** (the public API does not expose verified-only Home Timeline impressions).
   - **Media Library & Scheduled Posts:** Verify native MP4 upload and scheduling access.
3. **Profile Funnel Check:** Audit bio (specific proof of work vs. generic copy) and pinned post (should be a high-retention native video or flagship teardown).

## Step 2: Monetization Gap Diagnosis

Map the account's live numbers against current 2026 X monetization bars:
- **Original Content Rewards (Primary Target):**
  - `500` verified followers
  - `500,000` Home Timeline impressions from verified users in 90 days (**reply impressions do not count**)
  - Active Premium / Premium+ / Premium Business subscription + manual application in Creator Studio + bi-weekly payout setup ($30 min via X Money in US or Stripe + ID verification outside US)
- **Creator Subscriptions (Secondary Target):**
  - `2,000+` active verified followers + `5,000,000+` organic impressions in 3 months (unlocks Exclusive Threads)
- **Diagnose the Bottleneck:**
  - *High reply impressions + low verified followers:* Profile funnel leak (fix bio, pinned native video, and mutual builder conversations).
  - *Low original impressions + decent ER:* In-network distribution deficit; shift originals to native MP4 video and tighten the first 3 seconds.
  - *Low ER / high negative feedback:* Audit tone for spammy links, engagement bait, or off-niche topics.

## Step 3: Content & Early-Reply `<5 min` Execution Loop

Align daily execution with X's open-source For You ranking mechanics (late 2026):
- **Prioritize Native Video & Long-Form Originals:** Native video carries the highest algorithmic multiplier (35x a like in Dec 2026 code); upload MP4s via `studio.x.com/library`. Supplement with 1 flagship **X Article** every 2–4 weeks for deep-dive authority.
- **Protect Session Continuation:** Never place external `https://` links in the main post (external exits hurt the 5-minute session continuation signal). Put bare-domain or repo links in **self-reply #1** after publishing.
- **Run the Early-Reply `<5 min` Protocol (3 spaced waves/day):**
  - Target verified accounts in-niche posting `<5 minutes` ago with `<10` replies.
  - Write a natural, human reply: *(1)* validate one concrete technical/creative detail -> *(2)* add brief first-hand proof or relevant tool mention without pitching -> *(3)* end with one genuine, specific question.
  - Reply back to comments on your own originals to deepen mutual-follow affinity (28x reply weight on mutuals).
- **Avoid Negative Signals:** One Mute (-83x), Not Interested (-87x), or Report (-330x) erases hundreds of likes. Never copy-paste templates across threads.
- **Human Publish Gate:** Present drafts for human review and manual posting or native scheduling in Creator Studio.

## Step 4: Weekly Creator Studio Review (Once per Week)

1. Log week-over-week deltas for **Verified Followers** and **90-Day Home Timeline Verified Impressions** from Creator Studio.
2. Rank the week's original posts by **Profile Clicks** and **Video Retention** (ignore vanity bookmark counts, which carry 0 weight in the ranking formula).
3. Double down on the top 2 winning hooks/pillars; prune or rework the bottom 2.
4. Refresh the pinned post if a newer native video demo outperforms it.
5. Verify account standing (0 Community Notes, 0 policy warnings, 100% human-published).

## Output Checklist

Every playbook or audit produced with this skill must deliver:
- [ ] Dated live audit table (splitting Original Posts vs. Replies, plus Verified Followers vs. 500 target).
- [ ] Explicit Creator Studio vs. API capability gap notes (noting which metrics require Studio Web UI).
- [ ] Clear diagnosis of the #1 monetization bottleneck.
- [ ] Time-blocked daily SOP (originals + native video + early-reply `<5 min` waves + link-in-self-reply rule).
- [ ] Weekly Creator Studio review checklist and 30/60/90-day milestones.
- [ ] Zero auto-posting actions taken and zero fabricated metrics.
