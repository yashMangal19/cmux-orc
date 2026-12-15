// orc-status: cmux-orc's right-sidebar panel.
// In an Orc workspace (title ends in "-Orc") it lists that Orc's children, the ones that need you first;
// everywhere else it shows the Sessions overview: one row per Orc, then every independent session.
//   cmux right-sidebar set custom orc-status
//
// A sidebar cannot read files, and cmux's own session status misses or outlives what a session is doing. So
// `orc watch` writes the live status into the next line, and cmux reloads this file when it changes.
const LIVE = null;

const STALE_AFTER = 150; // seconds; the watcher writes at least once a minute
const RED = "#FF6961", AMBER = "#FFB340", BLUE = "#5EAEFF", GREEN = "#4CD471", GREY = "#8E8E93";
const GROUPS = [
  { id: "need", label: "Needs you", color: RED, states: ["needs you", "not started"], count: (n) => n + (n > 1 ? " need you" : " needs you") },
  { id: "exit", label: "Exited", color: AMBER, states: ["exited", "no tab"], count: (n) => n + " exited" },
  { id: "work", label: "Working", color: BLUE, states: ["working"], count: (n) => n + " working" },
  { id: "idle", label: "Idle", color: GREEN, states: ["idle"], count: (n) => n + " idle" },
  { id: "none", label: "Unknown", color: GREY, states: ["?"], count: (n) => n + " unknown" },
];
const groupOf = (r) => GROUPS.find((g) => g.states.includes(r?.st)) ?? GROUPS[4];
const isOrc = (w) => /-Orc$/.test(w.title ?? "");
const isManager = (w) => /^\W*sessions[ -]manager$/i.test(w.title ?? "");
const epoch = () => data.clock()?.epoch ?? 0;
const stale = () => LIVE !== null && epoch() - LIVE.at > STALE_AFTER;

function fmtAgo(secs) {
  const m = Math.max(0, Math.floor(secs / 60));
  if (m < 1) return "now";
  if (m < 60) return m + "m";
  const h = Math.floor(m / 60);
  return h < 48 ? h + "h" : Math.floor(h / 24) + "d";
}
const ago = (t) => { const s = fmtAgo(epoch() - t); return s === "now" ? "just now" : s + " ago"; };
const fmtTokens = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : Math.round(n / 1000) + "k");

// "✳ QA · case 41/88" -> { name: "QA", stage: "case 41/88" }
function splitTitle(title) {
  const t = String(title ?? "").replace(/^[^\w~./]+\s*/, "");
  const i = t.indexOf(" · ");
  return i < 0 ? { name: t, stage: "" } : { name: t.slice(0, i), stage: t.slice(i + 3) };
}

// Live values: these read the clock, so they move on between two writes of the watcher.
const stageLine = (r) => {
  if (!r?.stage) return "";
  // Sessions forget to update their stage; past an hour, say how old it is.
  return r.stageAt && epoch() - r.stageAt > 3600 ? "Said " + ago(r.stageAt) + ": " + r.stage : r.stage;
};
const metaLine = (r) => [
  r?.tok ? fmtTokens(r.tok) + " tokens" : "",
  r?.commit ? "commit " + ago(r.commit) : "",
].filter(Boolean).join(" · ");

const summary = (rows) => GROUPS.map((g) => ({ g, n: rows.filter((r) => groupOf(r) === g).length })).filter((x) => x.n);

// One flat keyed list. A row's key says which lines it has, because a row's template runs once per key.
function sessionEntry(id, r, more) {
  const e = { kind: "row", r, why: r?.why ?? "", stage: r?.stage ?? more.stage ?? "", ...more };
  e.meta = Boolean(r?.tok || r?.commit);
  e.key = ["r", id, e.why ? 1 : 0, e.stage ? 1 : 0, e.meta ? 1 : 0].join(":");
  return e;
}

// orc's registry holds the id that cmux puts in CMUX_SURFACE_ID. Here that is `tab.id`; `tab.surfaceId` is another id.
function orcEntries(w) {
  const out = [];
  const tabs = w.tabs ?? [];
  const live = LIVE?.orcs?.[w.id];
  const head = live ? LIVE.tabs[live.orc] : null;
  const kids = (live?.kids ?? []).map((sf) => ({ sf, r: LIVE.tabs[sf], tab: tabs.find((t) => t.id === sf) }));
  out.push({ key: "t:" + w.id, kind: "title", text: w.title, sub: head?.stage ?? splitTitle(tabs[0]?.title).stage, color: w.color });
  if (!live) {
    // No watcher data: show the tabs and say nothing about their state rather than something that may be wrong.
    for (const tab of tabs.slice(1)) {
      const t = splitTitle(tab.title);
      out.push(sessionEntry(tab.id, null, { name: t.name || "tab", stage: t.stage, wsId: w.id, surfaceId: tab.id, focused: tab.focused }));
    }
    out.push({ key: "n:" + w.id, kind: "note", text: "No live status. Run `orc pane` in this Orc's tab to start it." });
    return out;
  }
  if (head && groupOf(head).id === "need") {
    out.push(sessionEntry(live.orc, { ...head, stage: "" }, { name: "The Orc itself", stage: "", wsId: w.id, surfaceId: live.orc }));
  }
  if (!kids.length) out.push({ key: "e:" + w.id, kind: "note", text: "No children yet. The Orc starts one with `orc spawn`." });
  else out.push({ key: "c:" + w.id, kind: "counts", parts: summary(kids.map((k) => k.r)) });
  for (const g of GROUPS) {
    const mine = kids.filter((k) => groupOf(k.r) === g);
    if (!mine.length) continue;
    out.push({ key: "s:" + g.id, kind: "section", text: g.label, color: g.color });
    for (const k of mine) {
      out.push(sessionEntry(k.sf, k.r, {
        name: k.r.role, wsId: w.id, surfaceId: k.tab ? k.sf : null, focused: k.tab?.focused,
      }));
    }
  }
  return out;
}

function overviewEntries(all) {
  const out = [{ key: "t:overview", kind: "title", text: "Sessions", sub: "", color: null }];
  const orcs = all.filter(isOrc);
  if (orcs.length) out.push({ key: "s:orcs", kind: "section", text: "Orcs", color: GREY });
  for (const w of orcs) {
    const live = LIVE?.orcs?.[w.id];
    const kids = (live?.kids ?? []).map((sf) => LIVE.tabs[sf]);
    const head = live ? LIVE.tabs[live.orc] : null;
    const stuck = [...(groupOf(head).id === "need" ? ["the Orc"] : []), ...kids.filter((r) => groupOf(r).id === "need").map((r) => r.role)];
    const rest = summary(kids).filter((x) => x.g.id !== "need").map((x) => x.g.count(x.n)).join(" · ");
    const own = !live ? "no live status" : !kids.length ? "No children open" : "";
    const e = {
      kind: "orc", wsId: w.id, name: w.title, color: w.color, stage: head?.stage ?? "",
      why: stuck.length ? stuck.length + (stuck.length > 1 ? " need you: " : " needs you: ") + stuck.join(", ") : "",
      counts: rest || own, r: head,
    };
    e.key = ["o", w.id, e.why ? 1 : 0, e.counts ? 1 : 0, e.stage ? 1 : 0].join(":");
    out.push(e);
  }
  const solo = [];
  for (const w of all.filter((x) => !isOrc(x) && !isManager(x))) {
    const tabs = (w.tabs ?? []).filter((t) => LIVE?.tabs?.[t.id]);
    for (const t of tabs) {
      const r = LIVE.tabs[t.id];
      solo.push({ r, e: sessionEntry(t.id, r, { name: splitTitle(tabs.length > 1 ? r.name || t.title : w.title).name, wsId: w.id, surfaceId: t.id, plain: true }) });
    }
  }
  if (solo.length) out.push({ key: "s:solo", kind: "section", text: "Other sessions", color: GREY });
  solo.sort((a, b) => GROUPS.indexOf(groupOf(a.r)) - GROUPS.indexOf(groupOf(b.r)));
  out.push(...solo.map((x) => x.e));
  if (!LIVE) out.push({ key: "n:off", kind: "note", text: "Live status runs while an Orc is open." });
  return out;
}

const entries = computed(() => {
  const all = data.workspaces() ?? [];
  const sel = all.find((w) => w.selected);
  const out = sel && isOrc(sel) ? orcEntries(sel) : overviewEntries(all);
  if (stale()) out.splice(1, 0, { key: "n:stale", kind: "note", warn: true, text: "Status stopped updating " + ago(LIVE.at) + ". Run `orc pane` to restart it." });
  return out;
});

function jump(e) {
  cmux("workspace.select", { workspace_id: e.wsId });
  if (e.surfaceId) cmux("surface.focus", { surface_id: e.surfaceId, workspace_id: e.wsId });
}

const line = (text, size, color) => Text(text).font(size).color(color).lineLimit(1).truncation("tail").paddingLeading(15);
const rowColor = (r) => (stale() ? GREY : groupOf(r).color);

function titleRow(e) {
  return VStack({ spacing: 2 }, [
    HStack({ spacing: 6 }, [
      Circle({ size: 9 }).fill(() => e().color ?? "clear"),
      Text(() => e().text).font(15).weight("semibold").lineLimit(1),
      Spacer(),
    ]),
    Text(() => e().sub).font(11).color("secondary").lineLimit(2).truncation("tail"),
  ]).paddingHorizontal(10).paddingVertical(3);
}

function countsRow(e) {
  // A fixed number of slots: a template cannot add views later.
  const part = (i) => Text(() => { const p = e().parts[i]; return p ? (i ? "· " : "") + p.g.count(p.n) : ""; })
    .font(11).weight("semibold").color(() => (stale() ? GREY : e().parts[i]?.g.color ?? "secondary")).lineLimit(1);
  return HStack({ spacing: 4 }, [0, 1, 2, 3, 4].map(part).concat([Spacer()])).paddingHorizontal(10);
}

function sectionRow(e) {
  return Text(() => e().text).font(11).weight("semibold").color(() => (stale() ? GREY : e().color))
    .paddingHorizontal(10).paddingVertical(3);
}

function noteRow(e) {
  return Text(() => e().text).font(11).color(() => (e().warn ? AMBER : "secondary")).lineLimit(3).paddingHorizontal(10);
}

// Dot, name and time in this state; then why it needs you, what it last said it was doing, and tokens + last commit.
function sessionRow(e) {
  const first = e();
  const r = () => e().r;
  const lines = [
    HStack({ spacing: 7 }, [
      Circle({ size: 8 }).fill(() => rowColor(r())),
      Text(() => e().name).font(12).weight("medium").lineLimit(1).truncation("tail"),
      Spacer(),
      Text(() => (r()?.since ? fmtAgo(epoch() - r().since) : "")).font(10).monospaced().color("secondary"),
    ]),
  ];
  if (first.why) lines.push(line(() => e().why, 11, () => rowColor(r())));
  if (first.stage) lines.push(line(() => (r()?.stage ? stageLine(r()) : e().stage), 11, "secondary"));
  if (first.meta) lines.push(line(() => metaLine(r()), 10, "tertiary"));
  return Button(null, () => jump(e()), [VStack({ spacing: 2 }, lines)
    .paddingHorizontal(10).paddingVertical(5)
    .cornerRadius(8)
    .background(() => (!stale() && groupOf(r()).id === "need" ? "#FF696126" : e().focused ? "#7f7f7f2e" : null))
    .hoverBackground("#7f7f7f24")
    .frame({ maxWidth: "infinity" })]);
}

function orcRow(e) {
  const first = e();
  const lines = [
    HStack({ spacing: 7 }, [
      Circle({ size: 8 }).fill(() => e().color ?? GREY),
      Text(() => e().name).font(12).weight("semibold").lineLimit(1),
      Spacer(),
    ]),
  ];
  if (first.why) lines.push(line(() => e().why, 11, () => (stale() ? GREY : RED)).lineLimit(2));
  if (first.counts) lines.push(line(() => e().counts, 11, "secondary"));
  if (first.stage) lines.push(line(() => stageLine(e().r), 10, "tertiary"));
  return Button(null, () => cmux("workspace.select", { workspace_id: e().wsId }), [VStack({ spacing: 2 }, lines)
    .paddingHorizontal(10).paddingVertical(5)
    .cornerRadius(8)
    .hoverBackground("#7f7f7f24")
    .frame({ maxWidth: "infinity" })]);
}

const ROWS = { title: titleRow, counts: countsRow, section: sectionRow, note: noteRow, orc: orcRow, row: sessionRow };

sidebar(() =>
  VStack({ spacing: 4 }, [
    ForEach({ items: entries, key: (e) => e.key }, (e) => ROWS[e().kind](e)),
    Spacer(),
  ]).paddingHorizontal(6).paddingVertical(6),
  { surface: "glass" }
);
