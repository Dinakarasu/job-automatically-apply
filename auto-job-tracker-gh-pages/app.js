const STORAGE_STATUS_KEY = "autojob_statuses_v1";
const STORAGE_EVENTS_KEY = "autojob_events_v1";
const toastEl = document.getElementById("toast");

let allJobs = [];
let userStatuses = JSON.parse(localStorage.getItem(STORAGE_STATUS_KEY) || "{}");
let userEvents = JSON.parse(localStorage.getItem(STORAGE_EVENTS_KEY) || "[]");

const SKILLS = ["core java", "java", "j2ee", "servlets", "jsp", "jdbc", "html", "css", "mysql", "sql", "github", "oop"];
const SCAM_FLAGS = ["registration fee", "security deposit", "pay to apply", "training fee", "whatsapp only", "telegram only"];
const TRUSTED = ["tcs", "infosys", "wipro", "hcl", "cognizant", "accenture", "zoho", "freshworks", "amazon", "google", "microsoft", "ibm", "oracle", "paypal"];

function showToast(msg) {
  toastEl.textContent = msg;
  toastEl.classList.remove("hidden");
  setTimeout(() => toastEl.classList.add("hidden"), 3500);
}

function getStatus(jobId) {
  return userStatuses[jobId] || "DISCOVERED";
}

function setStatus(jobId, status) {
  userStatuses[jobId] = status;
  localStorage.setItem(STORAGE_STATUS_KEY, JSON.stringify(userStatuses));
  renderAll();
  showToast(`Status updated to ${status}`);
}

function notifyBrowser(title, body) {
  if ("Notification" in window && Notification.permission === "granted") {
    new Notification(title, { body });
  }
}

function scoreLocalJob(item) {
  const text = `${item.title} ${item.description || ""}`.toLowerCase();
  const matched = SKILLS.filter(s => text.includes(s));
  const matchScore = Math.min(100, matched.length * 15 + (item.title.toLowerCase().includes("java") ? 30 : 15));

  let trust = 70;
  const comp = (item.company_name || "").toLowerCase();
  if (TRUSTED.some(t => comp.includes(t))) trust += 25;
  if (SCAM_FLAGS.some(f => text.includes(f))) trust -= 50;
  if ((item.url || "").startsWith("https://")) trust += 5;
  trust = Math.max(0, Math.min(100, trust));
  const trustStatus = trust >= 75 ? "VERIFIED" : (trust >= 45 ? "CAUTION" : "BLOCKED");

  return {
    id: String(item.id || btoa(item.url || item.title).slice(0, 14)),
    title: item.title,
    company: item.company_name || "Unknown",
    location: item.candidate_required_location || "Remote",
    source: "Remotive Live",
    apply_url: item.url,
    salary: item.salary || "Not disclosed",
    match_score: matchScore,
    matched_skills: matched,
    trust_score: trust,
    trust_status: trustStatus
  };
}

async function loadFromRepoData() {
  try {
    const res = await fetch("./data/jobs.json?t=" + Date.now());
    if (res.ok) {
      const data = await res.json();
      document.getElementById("last-updated").textContent = "Updated: " + (data.last_updated || "Now");
      allJobs = data.jobs || [];
    }
  } catch (e) {
    console.warn("Could not load data/jobs.json:", e);
  }
  if (allJobs.length === 0) {
    await runLiveBrowserScan(true);
  } else {
    renderAll();
  }
}

async function runLiveBrowserScan(silent = false) {
  if (!silent) showToast("Scanning live Java job boards...");
  try {
    const res = await fetch("https://remotive.com/api/remote-jobs?search=java&limit=25");
    if (!res.ok) throw new Error("API error");
    const data = await res.json();
    const fresh = (data.jobs || []).map(scoreLocalJob);
    const existingIds = new Set(allJobs.map(j => j.id));
    let newCount = 0;
    fresh.forEach(j => {
      if (!existingIds.has(j.id)) {
        allJobs.unshift(j);
        newCount++;
      }
    });
    document.getElementById("last-updated").textContent = "Live scanned just now";
    renderAll();
    if (!silent) showToast(`Live scan complete: ${fresh.length} roles loaded (${newCount} new).`);
    if (newCount > 0) notifyBrowser("AutoJob Pulse", `${newCount} new Java/Software jobs found!`);
  } catch (e) {
    if (!silent) showToast("Live scan blocked by browser/network. Trigger GitHub Actions workflow instead.");
  }
}

function renderStats() {
  document.getElementById("stat-total").textContent = allJobs.length;
  document.getElementById("stat-verified").textContent = allJobs.filter(j => j.trust_status === "VERIFIED").length;
  document.getElementById("stat-applied").textContent = allJobs.filter(j => getStatus(j.id) === "APPLIED").length;
  const interviews = allJobs.filter(j => ["INTERVIEW", "SHORTLISTED", "OFFER"].includes(getStatus(j.id))).length +
                     userEvents.filter(e => ["INTERVIEW", "SHORTLISTED", "OFFER"].includes(e.status)).length;
  document.getElementById("stat-interviews").textContent = interviews;
}

function renderJobs() {
  const trustFilter = document.getElementById("filter-trust").value;
  const statusFilter = document.getElementById("filter-status").value;
  const filtered = allJobs.filter(j => {
    if (trustFilter && j.trust_status !== trustFilter) return false;
    if (statusFilter && getStatus(j.id) !== statusFilter) return false;
    return true;
  });

  const container = document.getElementById("jobs-list");
  if (!filtered.length) {
    container.innerHTML = '<div class="empty">No jobs match your filters. Click "Live Scan Now" to fetch listings.</div>';
    return;
  }

  container.innerHTML = filtered.map(j => {
    const st = getStatus(j.id);
    return `
      <div class="job-card">
        <div class="job-top">
          <div>
            <div class="job-title">${j.title}</div>
            <div class="job-meta">${j.company} · ${j.location} · ${j.source}</div>
          </div>
          <span class="badge">${st}</span>
        </div>
        <div class="badges">
          <span class="badge match">Match ${j.match_score}%</span>
          <span class="badge ${j.trust_status}">Trust ${j.trust_score}% (${j.trust_status})</span>
          ${(j.matched_skills || []).slice(0, 4).map(s => `<span class="badge">${s}</span>`).join("")}
        </div>
        <div class="job-actions">
          ${j.trust_status !== "BLOCKED"
            ? `<a class="btn primary sm" href="${j.apply_url}" target="_blank" rel="noopener" onclick="setStatus('${j.id}', 'APPLIED')">Apply &amp; Mark Applied</a>`
            : `<span class="badge BLOCKED">Blocked (Scam Risk)</span>`
          }
          <select onchange="setStatus('${j.id}', this.value)">
            ${["DISCOVERED", "APPLIED", "SHORTLISTED", "INTERVIEW", "OFFER", "REJECTED"]
              .map(opt => `<option value="${opt}" ${st === opt ? "selected" : ""}>${opt}</option>`).join("")}
          </select>
        </div>
      </div>
    `;
  }).join("");
}

function renderEvents() {
  const container = document.getElementById("events-list");
  if (!userEvents.length) {
    container.innerHTML = '<div class="empty">Log your Email, LinkedIn, or Naukri status updates above.</div>';
    return;
  }
  container.innerHTML = userEvents.map(e => `
    <div class="event-card">
      <div class="job-top">
        <div class="job-title">${e.company}</div>
        <span class="badge match">${e.status}</span>
      </div>
      <div class="job-meta">${e.source} · ${e.date}</div>
      ${e.note ? `<div class="job-meta">${e.note}</div>` : ""}
    </div>
  `).join("");
}

function renderAll() {
  renderStats();
  renderJobs();
  renderEvents();
}

window.setStatus = setStatus;

document.getElementById("btn-live-scan").addEventListener("click", () => runLiveBrowserScan(false));

document.getElementById("btn-notify").addEventListener("click", async () => {
  if (!("Notification" in window)) {
    showToast("Browser notifications are not supported here.");
    return;
  }
  const perm = await Notification.requestPermission();
  showToast(perm === "granted" ? "Browser alerts enabled!" : "Notification permission denied.");
});

document.getElementById("btn-export").addEventListener("click", () => {
  const blob = new Blob([JSON.stringify({ statuses: userStatuses, events: userEvents }, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "autojob-tracker-backup.json";
  a.click();
});

document.getElementById("event-form").addEventListener("submit", (e) => {
  e.preventDefault();
  userEvents.unshift({
    source: document.getElementById("ev-source").value,
    company: document.getElementById("ev-company").value.trim(),
    status: document.getElementById("ev-status").value,
    note: document.getElementById("ev-note").value.trim(),
    date: new Date().toLocaleDateString()
  });
  localStorage.setItem(STORAGE_EVENTS_KEY, JSON.stringify(userEvents));
  e.target.reset();
  renderAll();
  showToast("Status update saved.");
});

document.getElementById("filter-trust").addEventListener("change", renderJobs);
document.getElementById("filter-status").addEventListener("change", renderJobs);

loadFromRepoData();
