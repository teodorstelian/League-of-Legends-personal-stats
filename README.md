# Rift Journal

A local FastAPI dashboard for **League of Legends accounts on EUNE**, with champion mastery, saved match history, and performance totals. SQLite is created automatically; no frontend build step required.

## Run on Windows

Install Python 3.11 or newer, then run from this folder:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000.

The local `.env` file is already created and ignored by Git. Put your key after the equals sign:

```dotenv
RIOT_API_KEY=your-key-here
RIOT_ID=YourName#YourTag
DUO_RIOT_ID=DuoName#DuoTag
```

On a fresh clone, copy `.env.example` to `.env` first. The key is only sent from the server to Riot in the `X-Riot-Token` header. Never add it to frontend files. Updating `.env` takes effect on the next refresh without restarting the server. An explicitly configured `.env` value overrides the corresponding process environment variable.

## Behavior

- A background worker starts with the app and imports a target of 100 recent matches in batches of 20. Import 100 more extends the target; a batch may slightly exceed the target.
- SQLite lives in `data/journal.sqlite3`, ignored by Git. Matches are deduplicated per Riot ID and match ID. The import position, target, pause state, and player profile survive restarts. Keys are never stored in the database.
- The worker checks for new games once on startup and when Check new games is clicked. Periodic Riot fetching is disabled. Close the server and syncing stops; restart it to resume. Run only one server worker against this database.
- Pause/resume and import-more controls appear on both pages, along with saved count, target, oldest saved game, and status. An in-flight request may finish after pausing.
- Historical pagination uses a fixed end timestamp. Exhausting Riot's available history stops older imports; newer games are still checked automatically.
- Riot requests share a conservative 1.3-second spacing. On a 429 response the worker honors Retry-After and retries later; network/key failures also retry without losing saved matches.
- Dashboard and champion stats use all imported games for the chosen queue, not lifetime totals. Queue options are All, Solo/Duo and Flex. Profile/mastery/ranks refresh on startup and manual checks, and persisted data serves immediately after the initial setup.
- Pages poll sync status and refresh saved stats as imports progress. Search and Browse all cover all champions, including unplayed champions.
- Account and match requests use Europe routing; mastery and summoner requests use EUN1. Champion assets use the latest Data Dragon catalog cached for six hours.
- This version is a single-user local app. Keep it bound to localhost.

## Match analysis and Rift Score v4

`/trends` shows 12 weekly Rift Score bars, rolling last-30 vs previous-30-day comparisons, and champion form. Queue, role, and champion filters apply throughout. Weeks run Monday–Sunday in UTC; the current week is partial and empty weeks have no score. Select a bar for game/scored counts. Comparisons show score, win rate (percentage-point changes), deaths/game, damage/min, and vision/min with per-metric coverage. Rates divide totals by covered game minutes. Champion form needs three scored games in each period; changes of at least three score points are labeled improving/declining, otherwise steady. These are provisional descriptive labels, not significance tests; imported history may be incomplete. The page refreshes every 30 seconds while visible.

`/tier-list` automatically builds a personal champion tier list for each role from that role's saved ranked games. Queue filters and a minimum scored-game requirement (default three) control eligibility. S starts at 75, A at 60, B at 50, C at 40, and D below 40; thresholds match gauge colors. Champions are sorted by average, then sample size and name within tiers. Under-sampled/unscored picks are listed separately, and unknown-role games are excluded. The page refreshes every 30 seconds while visible. This is a personal performance ranking, not a global meta recommendation.

Top navigation links to Overview, Champions, Matches, and Lanes. `/champions` lists the full champion catalog with queue-aware scores, sample sizes, win rate, W/L, average K/D/A, and mastery. Search by name, filter played champions or minimum scored games, and sort by score (both directions), games, win rate, mastery, or name. Unscored champions sort last for either score direction. The directory refreshes every 30 seconds while visible; champion links open individual journals.

`/matches` is the dedicated saved-history page with queue, champion, and win/loss filters, sorting by date or score, item builds, score gauges, and 25-at-a-time display. Summary statistics use all matching games, not just the visible page. Background sync updates the list while preserving filters. The overview keeps only a five-game preview linking to the full page; match-detail back links return to Matches.

The dashboard and champion pages show average Rift Score and lane averages for the selected queue. Champion cards show each champion's average and scored/saved sample counts. Averages give every scored match equal weight, include valid zero scores, and exclude unscored/remake/unsupported matches. Fewer than five scored games is labeled as a small sample. Top, Jungle, Mid, Bot, and Support use Riot's team position; ARAM and unknown positions are separate groups. Averages update as details finish syncing. Scores across modes and roles have different provisional targets and should be interpreted with the sample and queue in mind.

Click any saved match to open both team scoreboards and inspect each player's final items, spells, runes, damage, economy, vision, objective pressure, healing, shielding, CC, and time dead. Full match responses are saved locally. The worker fills in details for previously saved summaries; opening a match can fetch missing details immediately. Item/spell/rune labels use the match's patch where Data Dragon provides it; unknown assets fall back to IDs with a warning.

Rift Score v4 scores each player independently using provisional role benchmarks defined in `app/scoring.py`. Targets are product choices, not measured population averages. Champion damage, gold, vision, objectives, and deaths are normalized per minute. Kill participation is based on the player's own team. Each metric uses an explicit piecewise-linear benchmark curve defined in `CURVES` in `app/scoring.py`; inputs are own/reference rate. Low output may earn zero, ordinary and strong anchors earn intermediate credit, and exceptional output earns 100. Survival permits full credit at deaths/min ≤0.05 (≤0.075 in ARAM) and reaches zero at 0.4 (0.6 in ARAM). Exact raw-rate anchors are shown on match pages. References are provisional design choices, not population statistics; game-phase adjustments are not applied. Opponents are context only and there is no win bonus.

Standard weights are damage 20%, participation 20%, survival 15%, economy 15%, vision 15%, objectives 15%. Support weights are combined damage + ally healing + shielding 20%, participation 25%, survival 20%, economy 10%, vision 20%, objectives 5%. ARAM excludes vision and objectives. Missing weights are rescaled; at least four metrics (three for ARAM) are needed. Role-specific targets and metric coverage appear on match pages. Unknown roles use an explicit general profile. Targets do not yet adjust for champion, rank, patch, or game phase. Scores are not official grades, percentiles, or rank estimates.

Startup recalculates every saved score from full match data. Old scores without full details are cleared until their details are imported, preventing mixed scoring versions in averages. The same v4 scorer is used for all participants, saved match rows, and aggregated stats.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp .pytest_cache/run
```

Tests mock Riot responses and do not require a real key.

API reference: https://developer.riotgames.com/apis/ · Routing and assets: https://developer.riotgames.com/docs/lol

History includes ranked, normal Draft, Blind Pick, Swiftplay, Quickplay and standard ARAM. Games under 180 seconds and flagged remakes are excluded. The dashboard, match library and champion pages default to ranked. Select All modes for combined stats. Refresh imports recent games across modes. Use Load more to extend history beyond the saved target.

## Archetypes and calibration

`/draft` combines role-specific comfort picks, optional same-role enemy matchup picks, and bans from the qualifying champion pool. Queue, role, period, and a minimum of at least three scores apply. Comfort ranking uses 80% average score + 20% win rate after separately shrinking each toward 50 by n/(n+5). Qualified matchups blend 60% comfort index + 40% matchup index. Sparse matchups fall back to comfort; no one-game counter claims are made. The selected enemy is excluded from your picks/bans. Actual averages and sample sizes remain visible; ranking indices are not win probabilities. Recent form is context only, requiring three scores per 30-day period. Draft requests read saved history and do not start Riot imports; use Refresh to rebuild the screen.

The matchup history inside `/draft` combines own-champion/opponent/role pairs and supports personal ban decisions. Queue, role, period, own-champion, and minimum-game filters apply to both sections. Ban evidence pools games against each same-role opponent within the selected champion pool. Raw priority is `0.7 * loss_rate + 0.3 * (100 - average_own_score)`; adjusted priority is `50 + (raw - 50) * n / (n + 5)`. Only adjusted priorities above 50 with at least max(3, selected minimum) games and scores appear. Samples below 10 are labeled limited evidence. No global meta, pick rate, ban rate, causal inference, or win prediction is claimed. Draft loads saved data when filters change or Refresh is selected, without initiating Riot imports.

Champion pages include matchup tables derived from saved participants without extra Riot requests. A matchup requires exactly one enemy with the same recognized team position. Unknown/ambiguous positions and missing detail rows are counted separately instead of guessing. Rows group by opponent champion and role; the selected queue plus local role and all-time/30-day filters apply. Win rate is match outcome, and Rift Score/K/D/A are the configured player's values. Tables can sort by games, score, or win rate and flag samples under five games.

Rift Score v4 uses the cached Riot catalog's primary champion tag plus role to select a provisional style. Tanks lower damage emphasis and add CC (damage taken is never rewarded); Mage/Marksman/Assassin carries emphasize damage and economy; Fighters use balanced combat weights. In Support, primary Tank selects tank support; primary Mage/Marksman/Assassin selects damage support without ally-healing requirements; other tagged supports use utility-support weights. Missing tags explicitly fall back to role weights. Solo-lane split overrides are listed in `app/archetypes.py`; they emphasize turret damage instead of generic objective damage and lower the KP target. These are app design choices, not official Riot classifications or calibrated population targets.

Match pages explain largest weighted contributions and largest gaps to full component scores. `/calibration` shows your overall histogram, mean/median, P10/P90, standard deviation, floor/ceiling counts, and grouped champion/role/archetype samples. Review flags need 10 games and a mean at least 10 points from the overall mean; they identify differences to inspect, not proven bias or significance. No targets change automatically. Current cached catalog tags are used for historical matches. Startup recalculates all saved v4 scores; missing raw details leave scores unavailable until imported.

Early-game analysis is available at `/early-game`. Use **Import missing timelines** to explicitly queue timelines for saved ranked matches with full details. The import persists progress, supports pause/resume, shares Riot rate limiting, and remembers unavailable timelines. New matches are not automatically added to this queue. The report uses cached timelines only, with queue, role, champion, and rolling 30-day filters; per-checkpoint coverage is shown separately. A lead is a positive gold difference against the recorded role opponent; conversion is the observed win rate among these leads. Checkpoints use a frame at or before the target within 90 seconds. Pre-10 deaths require a full ten-minute game window.

Draft combines picks, bans, and the full matchup history in one visible page, with shared role, queue, period, minimum games, and enemy filters. The standalone `/matchups` route has been removed; matchup APIs and champion-specific tables remain available.


The header profile switcher supports multiple EUNE Riot IDs using the same server-side API key. Profile selection is persisted locally and shared by this local app. Matches, details, statistics, and import progress remain keyed by Riot ID; raw timelines are shared by match ID. Switching reloads the overview, and each API request is pinned to its starting profile. Existing history is preserved. Background work follows the selected profile; return to a profile to continue its requested import.

`/duo` compares the active profile with another saved EUNE profile. It identifies both players by their stored PUUIDs, searches the union of saved match details, deduplicates match IDs, and includes only eligible ranked games on the same team. It shows shared wins/losses, each player's average Rift Score and K/D/A, champion/role combinations, and paginated match history. Queue and last-30-days filters apply throughout. Same team is not proof of a premade party. No additional Riot requests are triggered. Match links available only in the partner's saved history switch the active profile before opening details.

`DUO_RIOT_ID` adds the second EUNE profile to the switcher automatically, even with a fresh database, and makes it the preferred Duo partner. Both profiles share `RIOT_API_KEY`.

The overview includes recent form (last 20 games versus the previous 20), current and longest win/loss streaks, a linked results strip, time played, champion count, deathless games, and personal records for Rift Score, kills, assists, KDA ratio, CS/minute, and damage/minute. All use imported history for the active profile and selected queue. Record ties choose the newest match, and missing metrics are excluded individually.

Draft bans now use a stable evidence pool: lane bans include all own champions in the selected role; general bans consider every enemy-team champion across all own roles. Queue and period filters apply to both. Minimum games is applied after calculating priority and therefore changes qualification only, not the score. Each group shows up to five qualified candidates and a separate watchlist of up to three below-threshold candidates. Missing history is not replaced with invented data or global meta assumptions.

Calibration is a debugging tool at `/calibration`, intentionally omitted from the main navigation. Its API remains available at `/api/calibration`.

Match syncing is manual: press Refresh to check recent games and process queued history/details. Starting the app or switching profiles does not start or resume match imports. Queue 100 older increases the requested history target; press Refresh to process it. Pause sync is no longer shown.

Calibration diagnostics include component means, average weighted contributions, and zero/100 rates grouped by role or archetype using locally saved details. Duration bands, champion comparisons against role baselines weighted by scored-game role mix, and links to the five highest/lowest scored matches respect the selected queue. The champion minimum applies only to the champion table. Component coverage and role-comparison coverage are explicit; no targets or scores change automatically. Review labels below 10 games show limited evidence; differences below the 10-point threshold do not establish fairness.

Calibration also splits duration bands by match outcome with per-component rates and coverage, lists CC/objective raw rates and target ranges by role/archetype, and surfaces saved games under ten minutes with surrender flags. A read-only paired candidate doubles the CC reference from 1.5 to 3 seconds/min (moving the full-score anchor from 3 to 6); it shows archetype means, cap rates, and the ten largest match changes. This is a sensitivity experiment, not a validated replacement; it does not alter saved scores, history eligibility, or production scoring defaults.

V4 curve anchors are explicit product choices: damage/utility reaches 50 at 0.75× reference and 100 at 1.25×; economy reaches 50 at 0.8× and 100 at 1.1×; participation reaches 50 at 0.65× and 100 at 1.1×; vision reaches 50 at 0.65× and 100 at 1.3×; objectives/towers reach 50 at 0.3× and 100 at 1×; CC reaches 50 at 0.8× and 100 at 2×. Intermediate values interpolate continuously. These anchors are not fitted percentiles and do not force a particular score distribution. Restarting the server recalculates saved histories through the existing migration; summaries without details lose old-version scores until details arrive.


## Active duration candidate (v5-duration-1)

The app now uses the frozen experimental duration candidate by default. `app/duration_model.json` contains 63 role/archetype/metric slopes fitted on the earliest 445 of 742 saved matches; the latest 297 were held out, and both configured players were excluded from fitting. These are local selected samples, not population benchmarks. There is no automatic retraining. Existing component curves and weights remain; modeled reference rates vary with duration relative to 30 minutes, clamped to 10–50 minutes and a 0.7–1.3 multiplier. Unmodeled profiles, survival and participation retain their previous references. Match breakdowns show the base reference and multiplier, plus the previous v4 score alongside the active candidate score.

Restart the server to recalculate saved histories under the new version. To test, compare short, medium and long matches you know, inspecting the displayed multiplier and actual contributions. Calibration shows the active score. A lower duration gap does not prove better grades. To restore v4, set `DURATION_ENABLED = False` in `app/duration.py` and restart; the existing score migration recalculates all saved profiles back to v4. Old scores without details are cleared rather than mixed. Developer comparisons can call `score_player(..., duration_adjustment=False)` without changing the active mode. The benchmark/weight investigation scripts explicitly use the v4 baseline.

Exceptional output is active under score version `5-duration-1-extra120`. Positive component scores retain the existing curve through 100, then earn 110 at 1.25× the full-score rate, 116 at 1.5×, and 120 at 2×, interpolating with diminishing gains. Survival remains capped at 100. Weights stay fixed, final scores cap at 100, and match breakdowns show per-component weighted bonuses plus the effective overall bonus after the cap. Calibration counts components at or above 100 together. Setting `DURATION_ENABLED = False` and restarting restores v4 without exceptional credit. Developer comparisons can disable only the bonus via `exceptional_output=False`. Restart to recalculate stored scores.


## Active reviewed policy (v6 experimental)

V6 keeps the frozen duration model explicitly experimental and retains existing survival weights. Exceptional caps are now metric-specific: champion damage, ally utility and tower pressure 120; CC 110; economy, vision, kill participation, generic objective pressure and survival 100. Match breakdowns show each actual maximum and its bonus anchors. Final scores remain capped at 100. This is an explicit design policy, not a validated population grading system.

Champion reference infrastructure lives in `app/references.py` and `app/champion_references.json`. It is disabled with no records until an independent reference source is supplied. Supported champion+role metrics are damage, ally utility, CC and tower pressure. Records require champion, role, metric, positive finite reference rate, integer sample count of at least 30, source attribution and an explicit `independentOfRatedPlayers: true`. A sample blend n/(n+100) shrinks toward the archetype/role baseline, with total correction limited to ±20%. Missing, ambiguous, invalid or under-sampled records fall back. Each component displays source and sample coverage. Reference rates must share the metric's units and 30-minute normalization; do not use a raw personal mean as a reference. Increment the catalog id when publishing changed records so the score version changes. Loading attributed data does not itself validate it for rank, patch, champion, or duration fairness.

Economy still uses total gold/min; it is now labeled as including passive income. Same-role gold/min difference and available recorded 10/15/20-minute timeline gold leads appear as context only. No extra Riot calls occur, and missing timelines do not change scores. Survival is not reweighted because no reviewed replay evidence justifies a particular adjustment. There is no win bonus. Restart the server to recalculate saved histories under v6; comparisons can use `reviewed_policy=False` to reproduce prior metric caps. `reports/reviewed-policy-comparison.md` records a read-only same-match comparison, not independent gameplay validation.

Champion-reference experiment 1 is frozen under `reports/champion-candidate/`. It preserves baseline sources/hashes, exact chronological split, candidate references, and held-out comparisons. The builder `scripts/build_champion_candidate.py` uses other training participants only, excludes both configured identities, and refuses to overwrite an existing experiment. It never writes app reference configuration or saved scores. `score_player(..., reference_catalog=candidate)` supports explicit offline evaluation without mutating the active catalog. Match labels say “Champion reference not applied” when falling back; zero reference samples do not mean saved match history or duration models were ignored.

Matches remembers champion search, queue, result, sort, loaded-game count, and scroll position when returning from match details or champion journals. Champion journals remember queue and matchup filters/scroll per champion. Preferences live in sessionStorage per browser tab and active profile; unavailable storage falls back to normal navigation. Match-to-champion links carry queue and safe local return context. Browser Back and explicit return links reuse the saved view. Run the navigation checks with `node --test tests/view-state.test.cjs`.

Active v6 now uses `caps125` score versions: all positive metrics, including economy, vision, participation and objective pressure, may reach 125. Survival and the final score remain capped at 100. Existing full-score anchors remain: exceeding the full-score rate by 25% earns 112.5 component points, 50% earns 120, and 100% earns the maximum 125, with diminishing piecewise-linear gains. Components do not immediately receive 125 upon reaching a benchmark. Weights are unchanged. Restart to recalculate saved scores; earlier metric-cap policy descriptions above are historical.

The current caps125/duration formula is the standard Rift Score displayed throughout the app. User-facing pages omit scoring revision/experimental labels and old-version comparisons. Internal revision IDs remain for migration and reproducibility; this does not assert population validation. Match details show base score (after role/archetype/duration adjustments), effective exceptional bonus after the overall cap, final score, one strongest weighted contribution and one largest benchmark gap. The underlying scoring arithmetic is unchanged.

Match score cards now show only component score, own metric rate, weight and any bonus. Brief strength/improvement labels and the score equation remain. The “Scoring details in Calibration” link opens `/calibration?match=ID`, where full benchmark curves, reference coverage, duration multipliers, opponent context, method, and economic checkpoints are displayed for that match. Plain Calibration does not request individual match details. No score calculation changes.

Trends can compare rolling last-30-days vs preceding-30-days windows (default), or the latest 30 matching imported games vs the preceding 30. Queue/role/champion filters apply before game-window selection; all games occupy slots, while missing metrics remain excluded individually. Partial windows show actual sample sizes. Champion form uses the selected shared windows; weekly bars remain calendar-based. `/api/trends` accepts `comparison=days|games`.

Trends comparison count supports 30 (default), 50, or 100 in both Days and Games modes. The count applies to each window, including champion-form columns; weekly bars stay unchanged. `/api/trends` accepts `size=30|50|100`.

Early-game reports persist compact per-profile/per-match checkpoint and pre-10-death summaries. First use builds missing entries; subsequent requests avoid raw timeline parsing. Queue/champion/date filters apply in SQL, authoritative role filtering precedes raw timeline loading, and detail/timeline updates invalidate cached summaries. Source-checked cache writes are batched. Import status uses small timeline metadata rather than full JSON; metadata is backfilled lazily for older databases. Heavy report preparation runs off the server event loop. The browser refreshes reports only when import counts change, avoids overlapping status polls and stops polling while hidden. No additional Riot requests are required.


### LP tracking

Match rows and match analysis show observed LP changes. Champion stats include sortable net LP and the number of tracked games, respecting queue and role filters. Unknown LP is excluded from totals, not counted as zero.

Use the match library Refresh control before playing and after each ranked game to capture rank observations. Tracking attributes movement only when the queue's ranked record advances by one game and the latest two match IDs confirm that game. Older games, placements, rank resets, and gaps of multiple games remain unavailable. Observed changes can include dodge penalties or other rank adjustments; they are not per-match LP receipts from Riot. Solo/Duo, Flex, and player profiles are tracked separately.


Historical LP can also be imported from explicit League of Graphs match records using `storage.import_lp_records(player, records)`. Records contain `id`, integer `delta`, `queue`, and the source match URL. The importer requires an eligible match already saved under that player, validates queue and result direction, preserves existing conflicting values, and stores provenance in `lp_sources`. Imported changes contribute to the same filtered champion totals as observed changes. The local October 29 backfill manifest is saved under `data/leagueofgraphs-lp-2026-10-29.json` (ignored by Git).

### Swiftplay scores

All normal includes Draft, Swiftplay, Blind Pick and Quickplay. Draft and Swiftplay also have individual filters. Swiftplay uses standard role and champion weights. Its provisional gold/min and champion damage/min targets scale by 1.92 and 1.49 respectively. These are rounded ratios of median match-wide per-minute rates across 5 Swiftplay and 387 Classic matches lasting 12 to 31 minutes. The factors stay fixed between imports. Other targets, including combined healing and damage for utility supports, retain their usual duration adjustment.
