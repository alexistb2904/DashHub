const { html, state, editing, registerWidget, run, Key, Icon, Empty, openSheet, t, locale } = window.DashHub;

const github = () => state.value.github;

const REVIEW = { approved: "github.review_approved", changes: "github.review_changes", required: "github.review_required" };
const CI = { success: "github.ci_success", failure: "github.ci_failure", pending: "github.ci_pending", none: "github.ci_none" };

const count = (n) => (n == null ? "–" : n.toLocaleString(locale()));

const STEPS = [
  [60, "second"],
  [60, "minute"],
  [24, "hour"],
  [7, "day"],
  [4.35, "week"],
  [12, "month"],
  [Infinity, "year"],
];
function ago(ts) {
  if (!ts) return "";
  let n = ts - Date.now() / 1000;
  for (const [size, unit] of STEPS) {
    if (Math.abs(n) < size) return new Intl.RelativeTimeFormat(locale(), { numeric: "auto", style: "short" }).format(Math.round(n), unit);
    n /= size;
  }
  return "";
}

function Row({ w, p, mine }) {
  const open = p.url && !editing.value;
  const badge = p.draft ? "github.draft" : mine ? REVIEW[p.review] : null;
  const label = t("github.pr_label", {
    title: p.title,
    repo: p.repo,
    number: p.number,
    state: [mine ? t(CI[p.ci] ?? CI.none) : null, badge ? t(badge) : null].filter(Boolean).join(", "),
  });
  return html`
    <li>
      <button class="github-row" disabled=${!p.url} aria-label=${label} onClick=${() => open && run(w, "github.open_pr", { id: p.id })}>
        ${mine ? html`<i class=${`github-dot github-${p.ci}`} aria-hidden="true"></i>` : html`<${Icon} name="eye" size=${14} />`}
        <span class="github-title">${p.title}</span>
        ${badge && html`<span class=${`github-badge github-${p.draft ? "draft" : p.review}`}>${t(badge)}</span>`}
        ${
          w.repo !== false &&
          html`
          <span class="github-where">${p.repo} #${p.number}${!mine && p.author ? " · " + p.author : ""}</span>`
        }
      </button>
    </li>`;
}

function IssueRow({ w, p }) {
  return html`
    <li>
      <button class="github-row" disabled=${!p.url} aria-label=${t("github.issue_label", { title: p.title, repo: p.repo, number: p.number })}
        onClick=${() => p.url && !editing.value && run(w, "github.open_pr", { id: p.id })}>
        <${Icon} name="target" size=${14} />
        <span class="github-title">${p.title}</span>
        <span class="github-badge">${ago(p.updated)}</span>
        ${w.repo !== false && html`<span class="github-where">${p.repo} #${p.number}</span>`}
      </button>
    </li>`;
}

const SECTIONS = {
  mine: { title: "github.section_mine", items: "prs", total: "mine", none: "github.nothing_open", row: (w, p) => html`<${Row} key=${p.id} w=${w} p=${p} mine=${true} />` },
  review: {
    title: "github.section_review",
    items: "review_requests",
    total: "to_review",
    none: "github.nothing_to_review",
    row: (w, p) => html`<${Row} key=${p.id} w=${w} p=${p} />`,
  },
  issues: { title: "github.section_issues", items: "issues", total: "assigned", none: "github.nothing_assigned", row: (w, p) => html`<${IssueRow} key=${p.id} w=${w} p=${p} />` },
};
const SHOW = { both: ["mine", "review"], mine: ["mine"], review: ["review"], issues: ["issues"], all: ["mine", "review", "issues"] };

function Section({ w, name }) {
  const s = github();
  const part = SECTIONS[name];
  const items = s[part.items] ?? [];
  const shown = w.drafts === false ? items.filter((p) => !p.draft) : items;
  return html`
    <section class="github-section">
      <h3 class="github-head">${t(part.title)}<span>${count(s[part.total])}</span></h3>
      ${shown.length ? html`<ul>${shown.map((p) => part.row(w, p))}</ul>` : html`<p class="github-none">${t(part.none)}</p>`}
    </section>`;
}

function Lists({ w }) {
  return html`<div class="github-list">${(SHOW[w.show] ?? SHOW.both).map((name) => html`<${Section} key=${name} w=${w} name=${name} />`)}</div>`;
}

function Counts() {
  const s = github();
  const items = [
    ["alert", s.failing, "github.count_failing", s.failing ? " lit" : ""],
    ["eye", s.to_review, "github.count_review", s.to_review ? " lit" : ""],
    ["bell", s.unread, "github.count_unread", ""],
  ];
  return html`
    <div class="github-counts">
      ${items
        .filter(([, n]) => n != null)
        .map(
          ([icon, n, key, tone]) => html`
        <span key=${key} class=${`github-count${tone}`} title=${t(key)}>
          <${Icon} name=${icon} size=${14} /><b data-fit>${count(n)}${key === "github.count_unread" && s.unread_more ? "+" : ""}</b>
        </span>`
        )}
    </div>`;
}

function Sheet({ w }) {
  return html`
    <div class="sheet-body github-sheet">
      <h2 class="sheet-title">${t("github.name")}</h2>
      <div class="github-sheet-counts"><${Counts} /></div>
      <div class="github-body"><${Lists} w=${{ ...w, show: "all" }} /></div>
    </div>`;
}

function PullRequests({ w }) {
  const s = github();
  if (!s?.connected) return notConnected();
  if (w.w <= 2 || w.h <= 2) {
    return html`
      <${Key} class="github-compact" label=${t("github.open_the_list")} onPress=${() => openSheet(Sheet, { w })}>
        <${Icon} name="branch" size=${20} />
        <${Counts} />
      <//>`;
  }
  return html`
    <div class="github">
      <div class="github-top"><${Counts} /></div>
      <div class="github-body"><${Lists} w=${w} /></div>
    </div>`;
}

function repoKey(name) {
  const key = String(name || "")
    .trim()
    .replace(/^(?:https?:\/\/)?github\.com\//i, "")
    .replace(/\/+$/, "")
    .replace(/\.git$/i, "")
    .toLowerCase();
  return /^[a-z0-9](?:[a-z0-9]|-(?=[a-z0-9])){0,38}\/(?!\.{1,2}$)[a-z0-9._-]{1,100}$/.test(key) ? key : "";
}

function Stars({ w }) {
  const repo = repoKey(w.repository);
  const defaults = github()?.star_defaults;
  const list = (github()?.stars ?? []).filter((item) => (repo ? item.repo.toLowerCase() === repo : !w.repository && (!defaults || defaults.includes(item.repo.toLowerCase()))));
  if (repo && !list.length) return html`<${Empty} icon="star" title=${repo} hint=${t("github.stars_waiting")} />`;
  if (!list.length) return html`<${Empty} icon="star" title=${t("github.no_stars")} hint=${t("github.repository_help")} />`;
  return html`
    <ul class="github-stars">
      ${list.map(
        (r) => html`
        <li key=${r.repo} class="github-star">
          <span class="github-star-repo">${r.repo}</span>
          ${
            r.stars == null
              ? html`<span class="github-star-note">${t(r.error === "missing" ? "github.stars_missing" : "github.stars_waiting")}</span>`
              : html`
              <span class="github-star-count"><${Icon} name="star" size=${14} /><b>${count(r.stars)}</b></span>
              ${
                r.today != null &&
                html`
                <span class=${`github-star-delta${r.today > 0 ? " up" : ""}`}>
                  ${t("github.stars_today", { n: (r.today > 0 ? "+" : "") + count(r.today) })}
                </span>`
              }`
          }
        </li>`
      )}
    </ul>`;
}

function Feed({ w }) {
  const name = w.feed || "actions";
  const repo = repoKey(w.repository);
  const data = github()?.repos?.[`${repo}/${name}`];
  const items = (data?.items ?? []).filter((r) => name !== "actions" || !w.active_only || r.status === "pending");
  items.sort((a, b) => Number(b.status === "pending") - Number(a.status === "pending"));
  const title = t(`github.feed_${name}`);
  const hint = !repo ? t("github.repository_help") : !data ? t("github.stars_waiting") : data.error ? t("github.feed_unavailable") : t("github.feed_empty");
  return html`
    <div class="github-section github-feed">
      <h3 class="github-head">${title}<span title=${repo}>${repo}</span></h3>
      ${
        items.length
          ? html`<ul>${items.map(
              (item) => html`
        <li key=${item.id} class=${name === "actions" && item.status === "failure" ? "github-tailed" : ""}>
          ${
            name === "actions" &&
            item.status === "failure" &&
            html`<${Tail} w=${w} icon="refresh" label=${t("github.rerun_short")}
            action="github.rerun_run" params=${{ repository: repo, run: item.id.split("/").pop() }} />`
          }
          <button type="button" class="github-row" disabled=${!item.url}
            onClick=${() => !editing.value && run(w, "github.open_item", { id: item.id })}>
            <i class=${`github-dot github-${item.status}`} aria-hidden="true"></i>
            <span class="github-title">${item.title}</span>
            ${name === "actions" && html`<span class="github-badge">${t(CI[item.status] ?? CI.none)}</span>`}
            ${item.detail && html`<span class="github-where">${item.detail}</span>`}
          </button>
        </li>`
            )}</ul>`
          : html`<p class="github-none">${hint}</p>`
      }
    </div>`;
}

function FeedSheet({ w }) {
  return html`<div class="sheet-body"><${Feed} w=${w} /></div>`;
}

function Repository({ w }) {
  return w.w <= 2 || w.h <= 2
    ? html`<${Key} label=${t("github.repository_widget")} onPress=${() => openSheet(FeedSheet, { w })}>
        <${Icon} name="branch" size=${22} /><span>${t(`github.feed_${w.feed || "actions"}`)}</span><//>`
    : html`<div class="github"><div class="github-list github-feed-tile"><${Feed} w=${w} /></div></div>`;
}

function Tail({ w, icon, label, action, params }) {
  return html`<button type="button" class="github-tail" aria-label=${label} title=${label}
    onClick=${() => !editing.value && run(w, action, params)}><${Icon} name=${icon} size=${18} /></button>`;
}

const notConnected = () => html`<${Empty} icon="branch" title=${t("github.not_connected")} hint=${t("github.not_connected_hint")} />`;

const RANK = { failure: 0, pending: 1, success: 2, none: 3 };

function Branches({ w }) {
  const s = github();
  if (!s?.connected) return notConnected();
  const picked = (Array.isArray(w.repos) ? w.repos : []).map(repoKey).filter(Boolean);
  const all = s.branches ?? [];
  let rows = picked.length ? picked.map((r) => all.find((b) => b.repo.toLowerCase() === r)).filter(Boolean) : all.filter((b) => b.recent);
  if (w.failing_only) rows = rows.filter((b) => b.ci === "failure");
  rows = [...rows].sort((a, b) => RANK[a.ci] - RANK[b.ci]);
  const red = rows.filter((b) => b.ci === "failure").length;
  return html`
    <div class="github">
      <div class="github-list github-feed-tile">
        <section class="github-section">
          <h3 class="github-head">${t("github.ci_widget")}<span class=${red ? "lit" : ""}>${red ? t("github.ci_red", { n: count(red) }) : ""}</span></h3>
          ${
            rows.length
              ? html`<ul>${rows.map(
                  (b) => html`
            <li key=${b.id} class=${b.ci === "failure" ? "github-tailed" : ""}>
              ${
                b.ci === "failure" &&
                html`<${Tail} w=${w} icon="refresh" label=${t("github.rerun_short")}
                action="github.rerun" params=${{ repository: b.repo, branch: b.branch }} />`
              }
              <button type="button" class="github-row" disabled=${!b.url}
                aria-label=${t("github.branch_label", { repo: b.repo, branch: b.branch, state: t(CI[b.ci] ?? CI.none) })}
                onClick=${() => b.url && !editing.value && run(w, "github.open_item", { id: b.id })}>
                <i class=${`github-dot github-${b.ci}`} aria-hidden="true"></i>
                <span class="github-title">${b.repo}</span>
                <span class="github-badge">${b.branch}</span>
                <span class="github-where">${[b.title, ago(b.updated)].filter(Boolean).join(" · ")}</span>
              </button>
            </li>`
                )}</ul>`
              : html`<p class="github-none">${t(w.failing_only && (picked.length || all.length) ? "github.ci_all_green" : "github.ci_empty")}</p>`
          }
        </section>
      </div>
    </div>`;
}

const NOTE_ICONS = {
  PullRequest: "branch",
  Issue: "target",
  Release: "rocket",
  Discussion: "chat",
  CheckSuite: "pulse",
  Commit: "pulse",
  RepositoryVulnerabilityAlert: "shield",
  RepositoryDependabotAlertsThread: "shield",
};
const REASONS = new Set(["assign", "author", "comment", "mention", "review_requested", "team_mention", "ci_activity", "security_alert"]);
const PARTICIPATING = new Set(["assign", "author", "comment", "manual", "mention", "review_requested", "team_mention"]);

function Inbox({ w }) {
  const s = github();
  if (!s?.connected) return notConnected();
  if (s.unread == null) return html`<${Empty} icon="bell" title=${t("github.inbox_widget")} hint=${t("github.inbox_no_access")} />`;
  const notes = (s.inbox ?? []).filter((n) => !w.participating || PARTICIPATING.has(n.reason));
  return html`
    <div class="github">
      <div class="github-list github-feed-tile">
        <section class="github-section">
          <h3 class="github-head">${t("github.inbox_widget")}<span class="github-head-end">${count(s.unread)}${s.unread_more ? "+" : ""}
            ${
              s.unread > 0 &&
              html`<button type="button" class="github-head-btn" onClick=${() => !editing.value && run(w, "github.mark_read")}>
              <${Icon} name="check" size=${14} />${t("github.mark_all_read")}</button>`
            }</span></h3>
          ${
            notes.length
              ? html`<ul>${notes.map(
                  (n) => html`
            <li key=${n.id} class="github-tailed">
              <${Tail} w=${w} icon="check" label=${t("github.mark_one_read")} action="github.read_thread" params=${{ id: n.id }} />
              <button type="button" class="github-row" disabled=${!n.url}
                onClick=${() => n.url && !editing.value && run(w, "github.open_item", { id: n.id })}>
                <${Icon} name=${NOTE_ICONS[n.type] ?? "bell"} size=${14} />
                <span class="github-title">${n.title}</span>
                <span class="github-badge">${REASONS.has(n.reason) ? t(`github.reason_${n.reason}`) : ago(n.updated)}</span>
                <span class="github-where">${[n.repo, REASONS.has(n.reason) && ago(n.updated)].filter(Boolean).join(" · ")}</span>
              </button>
            </li>`
                )}</ul>`
              : html`<p class="github-none">${t("github.inbox_empty")}</p>`
          }
        </section>
      </div>
    </div>`;
}

function Activity({ w }) {
  const s = github();
  if (!s?.connected) return notConnected();
  const a = s.activity;
  if (!a) return html`<${Empty} icon="fire" title=${t("github.activity_widget")} hint=${t("github.stars_waiting")} />`;
  // shortcut: a tile cell is about 45 by 56 px and the numbers take about 70 px, measure the tile if layouts drift from that
  const weeks = Math.max(6, Math.min(53, Math.round((7 * (w.w * 45 - 28)) / Math.max(40, w.h * 56 - 70))));
  const all = a.days;
  const from = Math.max(0, (Math.ceil(all.length / 7) - weeks) * 7);
  const days = all.slice(from);
  const busy = [...all].filter((n) => n > 0).sort((x, y) => x - y);
  const cut = [0.25, 0.5, 0.75].map((q) => busy[Math.floor(q * (busy.length - 1))] ?? 1);
  const level = (n) => (n <= 0 ? 0 : n <= cut[0] ? 1 : n <= cut[1] ? 2 : n <= cut[2] ? 3 : 4);
  const cols = Math.ceil(days.length / 7);
  const stats = [
    ["github.activity_today", a.today],
    ["github.activity_week", a.week],
    ["github.activity_streak", a.streak],
  ];
  return html`
    <div class="github github-activity">
      <div class="github-activity-top">
        ${stats.map(
          ([key, n]) => html`<span key=${key} class=${`github-count${key === "github.activity_streak" && n ? " lit" : ""}`}>
          <b data-fit>${count(n)}</b>${t(key)}</span>`
        )}
      </div>
      <svg class="github-heat" viewBox=${`0 0 ${cols * 12 - 2} ${7 * 12 - 2}`} preserveAspectRatio="xMidYMid meet"
        role="img" aria-label=${t("github.activity_year", { n: count(a.total) })}>
        ${days.map(
          (n, i) =>
            n >= 0 &&
            html`<rect key=${i} x=${Math.floor(i / 7) * 12} y=${(i % 7) * 12} width="10" height="10" rx="2"
          class=${`github-heat-${level(n)}`} />`
        )}
      </svg>
      <p class="github-activity-year">${t("github.activity_year", { n: count(a.total) })}</p>
    </div>`;
}

registerWidget("github.prs", PullRequests);
registerWidget("github.ci", Branches);
registerWidget("github.inbox", Inbox);
registerWidget("github.activity", Activity);
registerWidget("github.stars", Stars);
registerWidget("github.repository", Repository);
