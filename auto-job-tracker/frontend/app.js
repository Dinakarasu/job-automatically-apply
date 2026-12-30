const toastEl = document.getElementById("toast");

function showToast(msg) {
  toastEl.textContent = msg;
  toastEl.classList.remove("hidden");
  setTimeout(() => toastEl.classList.add("hidden"), 3500);
}

async function loadStats() {
  const res = await fetch("/api/stats");
  const data = await res.json();
  document.getElementById("stat-total").textContent = data.total_jobs || 0;
  document.getElementById("stat-verified").textContent = (data.by_trust && data.by_trust.VERIFIED) || 0;
  document.getElementById("stat-applied-today").textContent = data.applied_today || 0;
  const interviews = ((data.by_status && data.by_status.INTERVIEW) || 0) +
                     ((data.by_status && data.by_status.SHORTLISTED) || 0);
  document.getElementById("stat-interviews").textContent = interviews;
}

async function loadJobs() {
  const trust = document.getElementById("filter-trust").value;
  const status = document.getElementById("filter-status").value;
  const params = new URLSearchParams();
  if (trust) params.set("trust_status", trust);
  if (status) params.set("status", status);

  const res = await fetch(`/api/jobs?${params.toString()}`);
  const jobs = await res.json();
  const container = document.getElementById("jobs-list");

  if (!jobs.length) {
    container.innerHTML = '<div class="empty">No jobs match the selected filters yet. Click "Scan Job Boards Now".</div>';
    return;
  }

  container.innerHTML = jobs.map(j => `
    <div class="job-card">
      <div class="job-top">
        <div>
          <div class="job-title">${j.title}</div>
          <div class="job-meta">${j.company} · ${j.location} · Source: ${j.source}</div>
        </div>
        <span class="badge">${j.status}</span>
      </div>
      <div class="badges">
        <span class="badge match">Match ${j.match_score}%</span>
        <span class="badge ${j.trust_status}">Trust ${j.trust_score}% (${j.trust_status})</span>
        ${(j.matched_skills || []).slice(0, 4).map(s => `<span class="badge">${s}</span>`).join("")}
      </div>
      <div class="job-actions">
        ${j.trust_status !== "BLOCKED"
          ? `<button class="btn primary sm" onclick="applyJob(${j.id})">Auto-Apply</button>`
          : `<span class="badge BLOCKED">Auto-Apply Blocked</span>`
        }
        <a class="btn secondary sm" href="${j.apply_url}" target="_blank" rel="noopener">Open Listing</a>
      </div>
    </div>
  `).join("");
}

async function loadEvents() {
  const res = await fetch("/api/events");
  const events = await res.json();
  const container = document.getElementById("events-list");
  if (!events.length) {
    container.innerHTML = '<div class="empty">No Email / LinkedIn / Naukri updates synced yet.</div>';
    return;
  }
  container.innerHTML = events.map(e => `
    <div class="event-card">
      <div class="job-top">
        <div class="job-title">${e.company}</div>
        <span class="badge match">${e.status}</span>
      </div>
      <div class="job-meta">${e.source} · ${e.subject || e.title}</div>
      ${e.snippet ? `<p class="job-meta" style="margin-top:0.4rem;">${e.snippet}</p>` : ""}
    </div>
  `).join("");
}

window.applyJob = async function(jobId) {
  showToast("Running Playwright auto-applier...");
  const res = await fetch(`/api/jobs/${jobId}/apply`, { method: "POST" });
  const data = await res.json();
  showToast(`${data.status}: ${data.details}`);
  await refreshAll();
};

async function refreshAll() {
  await Promise.all([loadStats(), loadJobs(), loadEvents()]);
}

document.getElementById("btn-scan").addEventListener("click", async () => {
  showToast("Scanning job boards...");
  const res = await fetch("/api/scan", { method: "POST" });
  const data = await res.json();
  showToast(`Scanned ${data.scanned} listings · ${data.added} new saved.`);
  await refreshAll();
});

document.getElementById("btn-sync").addEventListener("click", async () => {
  showToast("Syncing Email / LinkedIn / Naukri updates...");
  const res = await fetch("/api/sync-status", { method: "POST" });
  const data = await res.json();
  showToast(`Synced ${data.synced_events} status updates.`);
  await refreshAll();
});

document.getElementById("btn-push").addEventListener("click", async () => {
  const res = await fetch("/api/test-push", { method: "POST" });
  const data = await res.json();
  showToast(`Push status — ntfy: ${data.ntfy}, Telegram: ${data.telegram}`);
});

document.getElementById("filter-trust").addEventListener("change", loadJobs);
document.getElementById("filter-status").addEventListener("change", loadJobs);

refreshAll();
