import { useEffect, useState } from "react";

const API = import.meta.env.VITE_API_URL ?? "";

async function get(path) {
  const res = await fetch(`${API}/api/v1${path}`);
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json();
}

async function post(path, body) {
  const res = await fetch(`${API}/api/v1${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
  });
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json();
}

const priorityColour = {
  high: "bg-red-500/20 text-red-300 border-red-500/40",
  medium: "bg-amber-500/20 text-amber-300 border-amber-500/40",
  low: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
};

function Badge({ children, tone = "slate" }) {
  const tones = {
    slate: "bg-slate-800 text-slate-300 border-slate-700",
    ...priorityColour,
  };
  return (
    <span className={`inline-block rounded border px-2 py-0.5 text-xs font-medium ${tones[tone] ?? tones.slate}`}>
      {children}
    </span>
  );
}

function Card({ title, children }) {
  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-400">{title}</h2>
      {children}
    </section>
  );
}

export default function App() {
  const [overview, setOverview] = useState(null);
  const [complaints, setComplaints] = useState([]);
  const [correlations, setCorrelations] = useState([]);
  const [campaigns, setCampaigns] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [error, setError] = useState("");

  async function refresh() {
    try {
      const [ov, cs, co, ca, al] = await Promise.all([
        get("/overview"),
        get("/complaints"),
        get("/correlations"),
        get("/campaigns"),
        get("/alerts"),
      ]);
      setOverview(ov);
      setComplaints(cs);
      setCorrelations(co);
      setCampaigns(ca);
      setAlerts(al);
      setError("");
    } catch (e) {
      setError(`API not reachable (${e.message}). Start it with: uvicorn app.main:app --app-dir apps/api`);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function review(a, b, decision) {
    await post(`/correlations/${a}/${b}/review`, { decision, actor: "analyst-ui" });
    await refresh();
  }

  async function simulate() {
    await post("/monitor/simulate-successor", {});
    await refresh();
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">CyberSentinel AI</h1>
          <p className="text-sm text-slate-400">
            Campaign-aware cyber intelligence · every observation has a source · every action needs human authority
          </p>
        </div>
        <button onClick={simulate} className="rounded-lg bg-cyan-600 px-4 py-2 text-sm font-semibold hover:bg-cyan-500">
          Run monitoring sweep (demo successor)
        </button>
      </header>

      {error && <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-200">{error}</div>}

      {overview && (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-6">
          {[
            ["Complaints", overview.complaints],
            ["Domains", overview.domains],
            ["Campaigns", overview.campaigns],
            ["Proposed links", overview.proposed_links],
            ["Approved links", overview.approved_links],
            ["Open alerts", overview.open_alerts],
          ].map(([label, value]) => (
            <div key={label} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="text-2xl font-bold">{value}</div>
              <div className="text-xs uppercase tracking-wide text-slate-400">{label}</div>
            </div>
          ))}
        </div>
      )}

      {alerts.length > 0 && (
        <Card title="Successor alerts — queued for analyst review">
          <ul className="space-y-3">
            {alerts.map((a) => (
              <li key={a.id} className="rounded-lg border border-red-500/30 bg-red-500/5 p-3 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="high">{a.confidence} confidence</Badge>
                  <strong>{a.id}</strong> · campaign {a.campaign_id} · new domain(s): {a.new_domains.join(", ")}
                </div>
                <div className="mt-1 text-slate-300">
                  Matched: {a.matched_patterns.map((m) => `${m.pattern_type}=${m.value}`).join(", ")}
                </div>
                <div className="mt-1 text-xs text-slate-400">{a.rationale}</div>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Proposed & approved links">
          <ul className="space-y-2 text-sm">
            {correlations.map((c) => (
              <li key={`${c.a}-${c.b}-${c.rule_version}`} className="rounded border border-slate-800 p-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono">{c.a}</span> ↔ <span className="font-mono">{c.b}</span>
                  <Badge>{c.relation}</Badge>
                  <Badge>{c.status}</Badge>
                  <span className="ml-auto text-xs text-slate-400">score {c.score}</span>
                </div>
                <div className="mt-1 text-xs text-slate-400">
                  {c.signals.map((s) => `${s.type}=${s.value}`).join(" · ")}
                </div>
                {c.status === "proposed" && c.relation !== "unverified" && (
                  <div className="mt-2 flex gap-2">
                    <button onClick={() => review(c.a, c.b, "approved")} className="rounded bg-emerald-600 px-2 py-1 text-xs hover:bg-emerald-500">
                      Approve
                    </button>
                    <button onClick={() => review(c.a, c.b, "rejected")} className="rounded bg-slate-700 px-2 py-1 text-xs hover:bg-slate-600">
                      Reject
                    </button>
                  </div>
                )}
              </li>
            ))}
            {correlations.length === 0 && <li className="text-slate-400">No correlations yet.</li>}
          </ul>
        </Card>

        <Card title="Campaigns (from analyst-approved links only)">
          <ul className="space-y-2 text-sm">
            {campaigns.map((c) => (
              <li key={c.id} className="rounded border border-slate-800 p-2">
                <div className="font-mono font-semibold">{c.id}</div>
                <div className="text-slate-300">Members: {c.members.join(", ")}</div>
                <div className="mt-1 flex flex-wrap gap-1">
                  {c.template_hashes.length > 0 && <Badge>template {c.template_hashes[0].slice(0, 12)}</Badge>}
                  {c.indicators.upi?.map((u) => <Badge key={u}>UPI {u}</Badge>)}
                  {c.indicators.domain?.map((d) => <Badge key={d}>{d}</Badge>)}
                </div>
              </li>
            ))}
            {campaigns.length === 0 && <li className="text-slate-400">Approve at least one link to form a campaign.</li>}
          </ul>
        </Card>
      </div>

      <Card title="Complaints — triage signals for human review (scores are not probabilities of fraud)">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-400">
              <tr>
                <th className="py-2 pr-3">ID</th>
                <th className="py-2 pr-3">Platform</th>
                <th className="py-2 pr-3">Score</th>
                <th className="py-2 pr-3">Evidence</th>
                <th className="py-2 pr-3">Priority</th>
                <th className="py-2">Indicators</th>
              </tr>
            </thead>
            <tbody>
              {complaints.map((c) => (
                <tr key={c.complaint_id} className="border-t border-slate-800 align-top">
                  <td className="py-2 pr-3 font-mono">{c.complaint_id}</td>
                  <td className="py-2 pr-3">{c.platform}</td>
                  <td className="py-2 pr-3 font-semibold">{c.risk.rule_score}</td>
                  <td className="py-2 pr-3">{c.risk.evidence_confidence}</td>
                  <td className="py-2 pr-3"><Badge tone={c.risk.review_priority}>{c.risk.review_priority}</Badge></td>
                  <td className="py-2 text-xs text-slate-300">
                    {c.indicators.map((i) => (
                      <span key={`${i.type}-${i.value}`} className="mr-2 inline-block rounded bg-slate-800 px-1.5 py-0.5">
                        {i.type}: {i.value}
                      </span>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
