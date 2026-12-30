import React, { useState } from "react";
import StatCard from "./components/StatCard";
import { DifficultyPie, CategoryBar } from "./components/Charts";
import ActivityFeed from "./components/ActivityFeed";
import ActivityHeatmap from "./components/ActivityHeatmap";
import MovingAverageCard from "./components/MovingAverageCard";
import InsightsSection from "./components/InsightsSection";
import InsightsHighlightCard from "./components/InsightsHighlightCard";
import ProblemLibrary from "./components/ProblemLibrary";
import { recalculateStats } from "./services/dashboardStats";
import { triggerCSVDownload } from "./utils/csvExport";
import { SubmissionItem } from "./types";

const base = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");
type Snapshot = { history: SubmissionItem[]; repository?: string; bulk_enabled: boolean };

async function request(token: string, path: string, method = "GET", data?: unknown) {
  const response = await fetch(base + path, {
    method, cache: "no-store", redirect: "error",
    headers: { Authorization: "Bearer " + token, ...(data ? { "Content-Type": "application/json" } : {}) },
    body: data ? JSON.stringify(data) : undefined,
    signal: AbortSignal.timeout(path === "/bulk-sync" ? 180000 : 15000),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw Error(typeof error.detail === "string" ? error.detail : "Request failed (" + response.status + ").");
  }
  if (!response.headers.get("content-type")?.includes("application/json")) {
    throw Error("Configure VITE_API_BASE_URL to reach FastAPI.");
  }
  return response.json();
}

export default function App() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [access, setAccess] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [activeTab, setActiveTab] = useState<"overview" | "problems" | "revision" | "insights">("overview");
  const [toast, setToast] = useState<{ msg: string; type: "info" | "success" | "error" } | null>(null);

  function showToast(msg: string, type: "info" | "success" | "error" = "info") {
    setToast({ msg, type });
    setTimeout(() => setToast(null), 4500);
  }

  async function refresh(token = access, mutation?: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      if (mutation) await mutation();
      const next = await request(token, "/stats");
      if (!Array.isArray(next.history)) throw Error("Unexpected dashboard response.");
      setSnapshot(next);
      setAccess(token);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Service unavailable. Retry.");
    } finally {
      setBusy(false);
    }
  }

  if (!snapshot) return (
    <main className="signin">
      <h1>LeetSync Pro</h1>
      <p>Connect to your private practice dashboard.</p>
      <form className="record" onSubmit={e => {
        e.preventDefault();
        void refresh(String(new FormData(e.currentTarget).get("token") || "").trim());
      }}>
        <label>Owner access token<input name="token" type="password" autoComplete="off" required /></label>
        <button disabled={busy}>{busy ? "Connecting…" : "Connect"}</button>
      </form>
      {error && <p role="alert">{error}</p>}
    </main>
  );

  const stats = recalculateStats(snapshot.history);
  function handleUpdateProblem(id: string, updates: Partial<SubmissionItem>) {
    void refresh(access, () => request(access, "/practice/" + encodeURIComponent(id), "PATCH", updates));
  }
  function handleDeleteProblem(id: string) {
    void refresh(access, () => request(access, "/practice/" + encodeURIComponent(id), "DELETE"));
  }
  function handleDownloadLogs() {
    triggerCSVDownload(stats.history);
  }
  function handleBulkSync() {
    if (!confirm("Publish recent accepted submissions to " + snapshot?.repository + "?")) return;
    void refresh(access, async () => {
      const result = await request(access, "/bulk-sync", "POST", { limit: 10 });
      showToast(result.synced + " synced, " + result.skipped + " skipped, " + result.errors + " failed");
    });
  }
  const diff = stats.difficulty;
  const cats = stats.categories;
  const reviewProblems = stats.history.filter((p) => p.status === "Review");

  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      <header
        style={{
          background: "var(--surface)",
          borderBottom: "1px solid var(--border)",
          padding: "0 28px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          height: 60,
          position: "sticky",
          top: 0,
          zIndex: 30,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 10,
              fontFamily: "var(--font-mono)",
              fontWeight: 700,
              fontSize: 16,
              color: "var(--accent)",
              cursor: "pointer",
            }}
            onClick={() => setActiveTab("overview")}
          >
            <span>⚡ LEETSYNC PRO</span>
            <div
              style={{
                width: 8,
                height: 8,
                borderRadius: "50%",
                background: "#22c55e",
                boxShadow: "0 0 8px #22c55e",
              }}
              title="Sync Engine Online"
            />
          </div>

          {/* Navigation Tabs */}
          <nav style={{ display: "flex", gap: 4, marginLeft: 16 }}>
            <button
              onClick={() => setActiveTab("overview")}
              style={{
                background: activeTab === "overview" ? "var(--surface2)" : "transparent",
                border: "none",
                borderRadius: 6,
                padding: "6px 12px",
                color: activeTab === "overview" ? "var(--accent)" : "var(--muted)",
                fontSize: 13,
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              Dashboard
            </button>
            <button
              onClick={() => setActiveTab("problems")}
              style={{
                background: activeTab === "problems" ? "var(--surface2)" : "transparent",
                border: "none",
                borderRadius: 6,
                padding: "6px 12px",
                color: activeTab === "problems" ? "var(--accent)" : "var(--muted)",
                fontSize: 13,
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              All Problems ({stats.total})
            </button>
            <button
              onClick={() => setActiveTab("revision")}
              style={{
                background: activeTab === "revision" ? "var(--surface2)" : "transparent",
                border: "none",
                borderRadius: 6,
                padding: "6px 12px",
                color: activeTab === "revision" ? "#f59e0b" : "var(--muted)",
                fontSize: 13,
                fontWeight: 600,
                cursor: "pointer",
                display: "flex",
                alignItems: "center",
                gap: 6,
              }}
            >
              <span>Revision Queue</span>
              {reviewProblems.length > 0 && (
                <span
                  style={{
                    background: "#f59e0b22",
                    border: "1px solid #f59e0b",
                    color: "#f59e0b",
                    fontSize: 10,
                    padding: "1px 6px",
                    borderRadius: 10,
                    fontFamily: "var(--font-mono)",
                  }}
                >
                  {reviewProblems.length}
                </span>
              )}
            </button>
            <button
              onClick={() => setActiveTab("insights")}
              style={{
                background: activeTab === "insights" ? "var(--surface2)" : "transparent",
                border: "none",
                borderRadius: 6,
                padding: "6px 12px",
                color: activeTab === "insights" ? "#f59e0b" : "var(--muted)",
                fontSize: 13,
                fontWeight: 600,
                cursor: "pointer",
                display: "flex",
                alignItems: "center",
                gap: 6,
              }}
              title="Circadian rhythm, consistency grading, and peak productivity hours"
            >
              <span>💡 Insights</span>
            </button>
          </nav>
        </div>

        {/* Action Controls */}
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>

          <button className="session" disabled={busy} onClick={() => void refresh()}>Refresh</button>
          {snapshot.bulk_enabled && <button className="session" disabled={busy} onClick={handleBulkSync}>Sync to GitHub</button>}
          <button
            onClick={handleDownloadLogs}
            style={{
              background: "#1e293b",
              color: "#38bdf8",
              border: "1px solid var(--border)",
              borderRadius: 7,
              padding: "7px 13px",
              fontSize: 12,
              fontWeight: 600,
              cursor: "pointer",
              display: "inline-flex",
              alignItems: "center",
              gap: 6,
            }}
            title="Download CSV of all synced problem submissions for personal record-keeping"
            aria-label="Download All Sync Logs"
          >
            📥 Download Sync Logs
          </button>

          <button className="session" disabled={busy} onClick={() => { setAccess(""); setSnapshot(null); setError(""); }}>Disconnect</button>
        </div>
      </header>

      {/* Main Content Area */}
      <main style={{ flex: 1, padding: "28px 32px", maxWidth: 1160, margin: "0 auto", width: "100%" }}>

        <form className="record" onSubmit={event => {
          event.preventDefault();
          const form = event.currentTarget;
          const entry = Object.fromEntries(new FormData(form));
          void refresh(access, async () => {
            await request(access, "/practice", "POST", entry);
            form.reset();
            showToast("Practice recorded", "success");
          });
        }}>
          <label>Problem<input required maxLength={160} name="title" /></label>
          <label>Difficulty<select name="difficulty"><option>Easy</option><option>Medium</option><option>Hard</option></select></label>
          <label>Language<input required maxLength={50} name="language" /></label>
          <button disabled={busy}>Record practice</button>
        </form>
        {error && <p role="alert">{error}</p>}
        {/* TAB 1: OVERVIEW & DASHBOARD */}
        {activeTab === "overview" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
            {/* Stat Cards Section */}
            <section>
              <div
                style={{
                  fontFamily: "var(--font-mono)",
                  fontSize: 11,
                  color: "var(--muted)",
                  textTransform: "uppercase",
                  letterSpacing: "0.1em",
                  marginBottom: 14,
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                }}
              >
                <span>Overview</span>
                <hr style={{ flex: 1, height: 1, background: "var(--border)", border: "none" }} />
              </div>

              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
                  gap: 12,
                }}
              >
                <StatCard label="Total Solved" value={stats.total} color="var(--accent)" sub="unique problems" />
                <StatCard label="Easy" value={diff.Easy} color="var(--easy)" />
                <StatCard label="Medium" value={diff.Medium} color="var(--medium)" />
                <StatCard label="Hard" value={diff.Hard} color="var(--hard)" />
                <StatCard
                  label="Categories"
                  value={Object.keys(cats).length}
                  color="var(--blue)"
                  sub="distinct topics"
                />
                <StatCard
                  label="Streak"
                  value={`${stats.streak.currentStreak}d`}
                  color="#f89f1b"
                  sub={`Best: ${stats.streak.longestStreak} days`}
                />
              </div>
            </section>

            {/* Submission Heatmap Section */}
            <section>
              <ActivityHeatmap
                dailyActivity={stats.dailyActivity}
                currentStreak={stats.streak.currentStreak}
                longestStreak={stats.streak.longestStreak}
              />
            </section>

            {/* 7-Day Moving Average Productivity Trends Section */}
            <section>
              <MovingAverageCard dailyActivity={stats.dailyActivity} />
            </section>

            {/* Insights Highlight Card */}
            <section>
              <InsightsHighlightCard
                submissions={stats.history}
                dailyActivity={stats.dailyActivity}
                currentStreak={stats.streak.currentStreak}
                longestStreak={stats.streak.longestStreak}
                onOpenFullInsights={() => setActiveTab("insights")}
              />
            </section>

            {/* Breakdown Charts Section */}
            <section>
              <div
                style={{
                  fontFamily: "var(--font-mono)",
                  fontSize: 11,
                  color: "var(--muted)",
                  textTransform: "uppercase",
                  letterSpacing: "0.1em",
                  marginBottom: 14,
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                }}
              >
                <span>Breakdown</span>
                <hr style={{ flex: 1, height: 1, background: "var(--border)", border: "none" }} />
              </div>

              <div className="charts" style={{ display: "grid", gridTemplateColumns: "1fr 1.6fr", gap: 16 }}>
                <div
                  style={{
                    background: "var(--surface)",
                    border: "1px solid var(--border)",
                    borderRadius: 10,
                    padding: "20px 20px 12px",
                  }}
                >
                  <div
                    style={{
                      fontFamily: "var(--font-mono)",
                      fontSize: 12,
                      color: "var(--muted)",
                      marginBottom: 12,
                    }}
                  >
                    BY DIFFICULTY
                  </div>
                  <DifficultyPie data={diff} />
                </div>

                <div
                  style={{
                    background: "var(--surface)",
                    border: "1px solid var(--border)",
                    borderRadius: 10,
                    padding: "20px 20px 12px",
                  }}
                >
                  <div
                    style={{
                      fontFamily: "var(--font-mono)",
                      fontSize: 12,
                      color: "var(--muted)",
                      marginBottom: 12,
                    }}
                  >
                    BY TOPIC CATEGORY
                  </div>
                  <CategoryBar data={cats} />
                </div>
              </div>
            </section>

            {/* Recent Activity Section */}
            <section>
              <div
                style={{
                  fontFamily: "var(--font-mono)",
                  fontSize: 11,
                  color: "var(--muted)",
                  textTransform: "uppercase",
                  letterSpacing: "0.1em",
                  marginBottom: 14,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 8, flex: 1 }}>
                  <span>Recent Activity</span>
                  <hr style={{ flex: 1, height: 1, background: "var(--border)", border: "none" }} />
                </div>
                <button
                  onClick={() => setActiveTab("problems")}
                  style={{
                    background: "transparent",
                    border: "none",
                    color: "var(--blue)",
                    fontSize: 12,
                    cursor: "pointer",
                  }}
                >
                  View All in Table →
                </button>
              </div>

              <ActivityFeed history={stats.history} />
            </section>
          </div>
        )}

        {/* TAB 2: PROBLEM LIBRARY TABLE */}
        {activeTab === "problems" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div
              style={{
                fontFamily: "var(--font-mono)",
                fontSize: 11,
                color: "var(--muted)",
                textTransform: "uppercase",
                letterSpacing: "0.1em",
                display: "flex",
                alignItems: "center",
                gap: 8,
              }}
            >
              <span>Problem Catalog & Spaced Practice</span>
              <hr style={{ flex: 1, height: 1, background: "var(--border)", border: "none" }} />
            </div>

            <ProblemLibrary
              problems={stats.history}
              onUpdateProblem={handleUpdateProblem}
              onDeleteProblem={handleDeleteProblem}
            />
          </div>
        )}

        {/* TAB 3: REVISION QUEUE */}
        {activeTab === "revision" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div
              style={{
                fontFamily: "var(--font-mono)",
                fontSize: 11,
                color: "var(--muted)",
                textTransform: "uppercase",
                letterSpacing: "0.1em",
                display: "flex",
                alignItems: "center",
                gap: 8,
              }}
            >
              <span>Due for Practice & Review</span>
              <hr style={{ flex: 1, height: 1, background: "var(--border)", border: "none" }} />
            </div>

            <div
              style={{
                background: "var(--surface)",
                border: "1px solid var(--border)",
                borderRadius: 10,
                padding: "20px",
              }}
            >
              <p style={{ margin: "0 0 16px", color: "var(--muted)", fontSize: 13 }}>
                These are problems you have flagged for revision. Regularly practicing problems marked for review prevents memory decay for upcoming technical interviews.
              </p>

              {reviewProblems.length === 0 ? (
                <div
                  style={{
                    padding: "36px 16px",
                    textAlign: "center",
                    color: "var(--muted)",
                    fontSize: 13,
                    background: "var(--surface2)",
                    borderRadius: 8,
                  }}
                >
                  🎉 Great job! You have no problems currently pending review. Mark problems as &quot;Needs Review&quot; in the All Problems table to add them here.
                </div>
              ) : (
                <ProblemLibrary
                  problems={reviewProblems}
                  onUpdateProblem={handleUpdateProblem}
                  onDeleteProblem={handleDeleteProblem}
                />
              )}
            </div>
          </div>
        )}

        {/* TAB 4: INSIGHTS & CIRCADIAN FOCUS */}
        {activeTab === "insights" && (
          <InsightsSection
            submissions={stats.history}
            dailyActivity={stats.dailyActivity}
            currentStreak={stats.streak.currentStreak}
            longestStreak={stats.streak.longestStreak}
            onNavigateToProblems={() => setActiveTab("problems")}
          />
        )}
      </main>

      {/* Footer */}
      <footer
        style={{
          borderTop: "1px solid var(--border)",
          background: "var(--surface)",
          padding: "16px 32px",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontSize: 11,
          color: "var(--muted)",
          fontFamily: "var(--font-mono)",
        }}
      >
        <div>

          {snapshot.repository ? "Repository · " + snapshot.repository : "Private practice history"}
        </div>

        <div>
          <span>LeetSync Pro · Intelligent Categorizer & Sync Engine</span>
        </div>
      </footer>

      {/* Floating Toast Notification */}
      {toast && (
        <div
          style={{
            position: "fixed",
            bottom: 24,
            right: 24,
            background: "var(--surface)",
            border: `1px solid ${
              toast.type === "error"
                ? "#ef4444"
                : toast.type === "success"
                ? "#22c55e"
                : "var(--border)"
            }`,
            borderRadius: 8,
            padding: "12px 18px",
            fontSize: 13,
            boxShadow: "0 8px 24px rgba(0,0,0,0.6)",
            zIndex: 100,
            display: "flex",
            gap: 12,
            alignItems: "center",
            maxWidth: 380,
          }}
        >
          <span>{toast.msg}</span>
          <span
            style={{ cursor: "pointer", color: "var(--muted)", marginLeft: "auto" }}
            onClick={() => setToast(null)}
          >
            ✕
          </span>
        </div>
      )}
    </div>
  );
}
