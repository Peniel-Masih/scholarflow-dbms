let currentTab = 'dashboard';
let cachedStudents = [];
let cachedSchemes = [];
let cachedDisbursements = [];
let cachedDashboard = null;
let appStatusFilter = '';
let disbChartInstance = null;
let statusChartInstance = null;
let sqlDrawerOpen = false;

const TAB_META = {
    dashboard: ['Executive Dashboard', 'Real-time Relational SQL analytics across 80 B.Tech students & normalized aid tables'],
    students: ['80-Student Registry & Financial Profiles', 'Full CRUD with 1:1 3NF financial extension and ON DELETE CASCADE'],
    scholarships: ['Scholarship Schemes Catalog', 'Manage criteria, award pools, and SQL trigger-enforced slot caps'],
    eligibility: ['Auto-Eligibility Engine', 'Instant multi-table INNER JOIN matching students against scholarship cutoffs'],
    applications: ['Applications & Approval Pipeline', 'Committee workflow with UNIQUE constraints and automatic slot trigger validation'],
    disbursements: ['Disbursement Ledger', 'ACID transaction-backed fund release (BEGIN IMMEDIATE / COMMIT) & printable vouchers'],
    sqllab: ['Live SQL Showcase & 3NF ER Explorer', 'Interactive relational schema explorer & live SQL console built for DBMS viva']
};

const AVATAR_GRADIENTS = [
    'linear-gradient(135deg,#0c2d73,#2563eb)',
    'linear-gradient(135deg,#0284c7,#38bdf8)',
    'linear-gradient(135deg,#1d4ed8,#0ea5e9)',
    'linear-gradient(135deg,#0369a1,#22d3ee)',
    'linear-gradient(135deg,#1e3a8a,#3b82f6)'
];

function fmtINR(n) {
    return '₹' + Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 });
}

function fmtDate(d) {
    if (!d) return '—';
    return String(d).slice(0, 10);
}

function esc(str) {
    return String(str ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

function getInitials(name) {
    return String(name || 'ST').trim().split(/\s+/).slice(0, 2).map(w => w[0] || '').join('').toUpperCase();
}

function avatarStyle(seed) {
    return AVATAR_GRADIENTS[Math.abs(Number(seed || 0)) % AVATAR_GRADIENTS.length];
}

function highlightSql(sql) {
    let safe = esc(sql);
    safe = safe.replace(/'([^']*)'/g, `<span class="sql-str">'$1'</span>`);
    safe = safe.replace(/\b(SELECT|FROM|INNER JOIN|LEFT JOIN|RIGHT JOIN|JOIN|ON|WHERE|AND|OR|NOT IN|IN|GROUP BY|ORDER BY|HAVING|LIMIT|INSERT INTO|VALUES|UPDATE|SET|DELETE FROM|AS|CASE|WHEN|THEN|ELSE|END|BEGIN IMMEDIATE|BEGIN|COMMIT|ROLLBACK|UNION ALL|OVER|PARTITION BY|DESC|ASC|DISTINCT|ON CONFLICT|DO UPDATE)\b/gi, `<span class="sql-kw">$1</span>`);
    safe = safe.replace(/\b(COUNT|SUM|AVG|ROUND|COALESCE|DENSE_RANK|MAX|MIN|CAST)\b/gi, `<span class="sql-fn">$1</span>`);
    return safe;
}

function animateNumber(el, target, isCurrency = false) {
    const endVal = Number(target || 0);
    const duration = 560;
    const t0 = performance.now();
    function step(now) {
        const p = Math.min(1, (now - t0) / duration);
        const eased = 1 - Math.pow(1 - p, 3);
        const val = Math.round(endVal * eased);
        el.textContent = isCurrency ? fmtINR(val) : val.toLocaleString('en-IN');
        if (p < 1) requestAnimationFrame(step);
        else el.textContent = isCurrency ? fmtINR(endVal) : endVal.toLocaleString('en-IN');
    }
    requestAnimationFrame(step);
}

function launchConfetti() {
    const canvas = document.getElementById('confettiCanvas');
    if (!canvas) return;
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
    const ctx = canvas.getContext('2d');
    const colors = ['#1d4ed8', '#0ea5e9', '#38bdf8', '#ffffff', '#10b981', '#fbbf24'];
    const particles = Array.from({ length: 65 }, () => ({
        x: canvas.width * (0.35 + Math.random() * 0.3),
        y: canvas.height * 0.32,
        vx: (Math.random() - 0.5) * 14,
        vy: -Math.random() * 11 - 4,
        size: 5 + Math.random() * 6,
        color: colors[Math.floor(Math.random() * colors.length)],
        rot: Math.random() * Math.PI * 2,
        vrot: (Math.random() - 0.5) * 0.28,
        life: 1
    }));
    function tick() {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        let alive = false;
        particles.forEach(p => {
            p.x += p.vx;
            p.y += p.vy;
            p.vy += 0.34;
            p.rot += p.vrot;
            p.life -= 0.016;
            if (p.life > 0) {
                alive = true;
                ctx.save();
                ctx.globalAlpha = Math.max(0, p.life);
                ctx.translate(p.x, p.y);
                ctx.rotate(p.rot);
                ctx.fillStyle = p.color;
                ctx.fillRect(-p.size / 2, -p.size / 2, p.size, p.size * 0.6);
                ctx.restore();
            }
        });
        if (alive) requestAnimationFrame(tick);
        else ctx.clearRect(0, 0, canvas.width, canvas.height);
    }
    requestAnimationFrame(tick);
}

function setTheme(theme) {
    const valid = ['azure', 'sky', 'navy'].includes(theme) ? theme : 'azure';
    document.documentElement.setAttribute('data-theme', valid);
    localStorage.setItem('scholarflow_azure_theme', valid);
    ['azure', 'sky', 'navy'].forEach(t => {
        const btn = document.getElementById(`theme-btn-${t}`);
        if (!btn) return;
        if (t === valid) {
            btn.className = 'flex-1 py-1.5 rounded-lg text-[11px] font-extrabold bg-gradient-to-r from-blue-500 to-sky-400 text-white shadow';
        } else {
            btn.className = 'flex-1 py-1.5 rounded-lg text-[11px] font-semibold text-sky-200/75 hover:text-white transition';
        }
    });
    if (cachedDashboard && currentTab === 'dashboard') {
        renderCharts(cachedDashboard.schemes, cachedDashboard.kpis);
    }
}

function toggleSidebar() {
    if (window.innerWidth <= 1024) {
        document.body.classList.toggle('sidebar-mobile-open');
    } else {
        document.body.classList.toggle('sidebar-collapsed');
    }
}

function showToast(msg, type = 'success') {
    const el = document.createElement('div');
    const styles = {
        success: 'bg-blue-950/95 border-emerald-400/60 text-emerald-200',
        error: 'bg-rose-950/95 border-rose-400/60 text-rose-100',
        info: 'bg-blue-950/95 border-sky-400/60 text-sky-100'
    };
    const icons = {
        success: 'fa-circle-check text-emerald-400',
        error: 'fa-triangle-exclamation text-rose-400',
        info: 'fa-circle-info text-sky-300'
    };
    el.className = `px-4 py-3 rounded-xl border shadow-2xl text-xs font-semibold flex items-start gap-2.5 backdrop-blur-md ${styles[type] || styles.info}`;
    el.style.animation = 'popIn 0.2s ease-out';
    el.innerHTML = `<i class="fa-solid ${icons[type] || icons.info} mt-0.5"></i><span>${esc(msg)}</span>`;
    document.getElementById('toastContainer').appendChild(el);
    setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity 0.3s'; setTimeout(() => el.remove(), 300); }, 4200);
}

async function api(url, opts = {}) {
    const res = await fetch(url, {
        headers: { 'Content-Type': 'application/json' },
        ...opts
    });
    const data = await res.json();
    refreshSqlLog();
    if (!res.ok) throw new Error(data.error || 'Request failed');
    return data;
}

function switchTab(tab) {
    currentTab = tab;
    document.body.classList.remove('sidebar-mobile-open');
    document.querySelectorAll('.nav-item').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.tab === tab);
    });
    document.querySelectorAll('.tab-view').forEach(sec => {
        sec.classList.toggle('hidden', sec.id !== `tab-${tab}`);
    });
    document.getElementById('pageTitle').textContent = TAB_META[tab][0];
    document.getElementById('pageSubtitle').textContent = TAB_META[tab][1];
    refreshCurrentTab();
}

function refreshCurrentTab() {
    const icon = document.getElementById('refreshIcon');
    if (icon) {
        icon.classList.add('fa-spin');
        setTimeout(() => icon.classList.remove('fa-spin'), 450);
    }
    if (currentTab === 'dashboard') loadDashboard();
    else if (currentTab === 'students') loadStudents();
    else if (currentTab === 'scholarships') loadScholarships();
    else if (currentTab === 'eligibility') loadEligibility();
    else if (currentTab === 'applications') loadApplications();
    else if (currentTab === 'disbursements') loadDisbursements();
}

async function checkHealth() {
    const badge = document.getElementById('dbStatusBadge');
    try {
        const data = await api('/api/health');
        badge.innerHTML = `
            <span class="w-2.5 h-2.5 rounded-full bg-emerald-400 shadow-lg shadow-emerald-400/50"></span>
            <div class="truncate">
                <div class="font-bold text-white">SQL Engine Live</div>
                <div class="text-[10px] text-sky-200/80 font-mono-code">DB: ${esc(data.info.db_name)} • ${data.info.student_count} rows</div>
            </div>`;
        document.getElementById('navStuBadge').textContent = data.info.student_count;
        document.getElementById('navSchemeBadge').textContent = data.info.scheme_count;
    } catch (e) {
        badge.innerHTML = `
            <span class="w-2.5 h-2.5 rounded-full bg-rose-500"></span>
            <div class="truncate">
                <div class="font-bold text-rose-300">DB Disconnected</div>
                <div class="text-[10px] text-sky-200/70">Check server.py terminal</div>
            </div>`;
        showToast('Database connection error: ' + e.message, 'error');
    }
}

async function loadDashboard() {
    try {
        const data = await api('/api/dashboard');
        cachedDashboard = data;
        const k = data.kpis;
        animateNumber(document.getElementById('kpiStudents'), k.total_students, false);
        document.getElementById('kpiAvgCgpa').textContent = `Batch Avg CGPA: ${k.avg_cgpa}`;
        animateNumber(document.getElementById('kpiEligible'), k.eligible_students, false);
        document.getElementById('kpiSchemes').textContent = `Across ${k.total_schemes} active schemes`;
        const eligPct = k.total_students ? Math.round((k.eligible_students / k.total_students) * 100) : 0;
        document.getElementById('kpiEligPct').textContent = `${eligPct}% eligible`;
        animateNumber(document.getElementById('kpiApps'), k.total_applications, false);
        document.getElementById('kpiAppSplit').textContent = `Pending: ${k.pending_applications} • Approved: ${k.approved_applications} • Rejected: ${k.rejected_applications}`;
        animateNumber(document.getElementById('kpiDisbursed'), k.total_disbursed, true);

        const pct = k.total_slots ? Math.round((k.filled_slots / k.total_slots) * 100) : 0;
        document.getElementById('kpiSlots').textContent = `Slots Filled: ${k.filled_slots} / ${k.total_slots} (${pct}%)`;
        document.getElementById('kpiSlotsBar').style.width = `${Math.min(100, pct)}%`;

        const pendBadge = document.getElementById('navPendingBadge');
        if (k.pending_applications > 0) {
            pendBadge.textContent = k.pending_applications;
            pendBadge.classList.remove('hidden');
        } else {
            pendBadge.classList.add('hidden');
        }
        document.getElementById('navStuBadge').textContent = k.total_students;
        document.getElementById('navSchemeBadge').textContent = k.total_schemes;

        document.getElementById('sectionSummaryBody').innerHTML = data.sections.map(s => `
            <tr>
                <td><span class="badge badge-info">Section ${esc(s.section)}</span></td>
                <td class="font-bold text-heading">${s.student_count}</td>
                <td>
                    <div class="flex items-center gap-2">
                        <span class="font-mono-code font-bold text-accent">${s.avg_cgpa}</span>
                        <div class="w-16 h-2 rounded-full bg-blue-500/15 overflow-hidden hidden sm:block">
                            <div class="h-full bg-gradient-to-r from-blue-600 to-sky-400 rounded-full" style="width:${Math.min(100, Number(s.avg_cgpa) * 10)}%"></div>
                        </div>
                    </div>
                </td>
                <td class="font-mono-code font-semibold text-heading">${fmtINR(s.avg_income)}</td>
                <td><span class="badge badge-cyan">${s.applications_count}</span></td>
            </tr>`).join('');

        document.getElementById('recentDisbBody').innerHTML = data.recentDisbursements.length
            ? data.recentDisbursements.map(d => `
                <tr class="cursor-pointer" onclick="openStudentProfile(${d.roll_no})">
                    <td>
                        <div class="flex items-center gap-2.5">
                            <span class="avatar-ring" style="background:${avatarStyle(d.roll_no)}">${getInitials(d.student_name)}</span>
                            <div>
                                <div class="font-bold text-heading">${esc(d.student_name)}</div>
                                <div class="text-[11px] text-sub">Roll #${d.roll_no}</div>
                            </div>
                        </div>
                    </td>
                    <td class="text-xs text-sub font-medium">${esc(d.scheme_name)}</td>
                    <td class="font-extrabold text-emerald-600 font-mono-code">${fmtINR(d.amount_paid)}</td>
                    <td>
                        <span class="badge badge-cyan">${esc(d.payment_mode)}</span>
                        <div class="text-[10px] font-mono-code text-faint mt-0.5">${esc(d.transaction_ref)}</div>
                    </td>
                </tr>`).join('')
            : `<tr><td colspan="4" class="text-center text-sub py-6">No disbursements yet.</td></tr>`;

        renderCharts(data.schemes, k);
    } catch (e) {
        showToast(e.message, 'error');
    }
}

function renderCharts(schemes, kpis) {
    const isNavy = document.documentElement.getAttribute('data-theme') === 'navy';
    const tickColor = isNavy ? '#93c5fd' : '#3b5580';
    const gridColor = isNavy ? 'rgba(56,189,248,0.12)' : 'rgba(37,99,235,0.08)';
    const donutBorder = isNavy ? '#0b1f4a' : '#ffffff';

    const ctx1 = document.getElementById('disbursementChart').getContext('2d');
    const barGrad1 = ctx1.createLinearGradient(0, 0, 0, 260);
    barGrad1.addColorStop(0, '#0ea5e9');
    barGrad1.addColorStop(0.55, '#2563eb');
    barGrad1.addColorStop(1, '#1e3a8a');

    const barGrad2 = ctx1.createLinearGradient(0, 0, 0, 260);
    barGrad2.addColorStop(0, '#38bdf8');
    barGrad2.addColorStop(1, '#0284c7');

    if (disbChartInstance) disbChartInstance.destroy();
    disbChartInstance = new Chart(ctx1, {
        type: 'bar',
        data: {
            labels: schemes.map(s => s.scheme_name.split(' ').slice(0, 2).join(' ')),
            datasets: [{
                label: 'Disbursed (₹)',
                data: schemes.map(s => Number(s.total_disbursed)),
                backgroundColor: schemes.map((_, i) => i % 2 === 0 ? barGrad1 : barGrad2),
                borderRadius: 12,
                borderSkipped: false,
                maxBarThickness: 50
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 750, easing: 'easeOutQuart' },
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: '#071942',
                    titleColor: '#e0f2fe',
                    bodyColor: '#38bdf8',
                    padding: 12,
                    cornerRadius: 10,
                    callbacks: { label: ctx => ' ' + fmtINR(ctx.raw) }
                }
            },
            scales: {
                x: { ticks: { color: tickColor, font: { size: 11, weight: '600' } }, grid: { display: false } },
                y: { ticks: { color: tickColor, callback: v => '₹' + (v / 1000) + 'k' }, grid: { color: gridColor } }
            }
        }
    });

    const ctx2 = document.getElementById('statusChart').getContext('2d');
    if (statusChartInstance) statusChartInstance.destroy();
    statusChartInstance = new Chart(ctx2, {
        type: 'doughnut',
        data: {
            labels: ['Approved', 'Pending', 'Rejected'],
            datasets: [{
                data: [kpis.approved_applications, kpis.pending_applications, kpis.rejected_applications],
                backgroundColor: ['#0ea5e9', '#1d4ed8', '#94a3b8'],
                borderColor: donutBorder,
                borderWidth: 4,
                hoverOffset: 8
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '66%',
            animation: { animateRotate: true, animateScale: true, duration: 800 },
            plugins: {
                legend: { position: 'bottom', labels: { color: tickColor, padding: 14, font: { size: 12, weight: '700' } } }
            }
        }
    });
}

async function loadStudents() {
    try {
        const search = document.getElementById('stuSearch').value;
        const section = document.getElementById('stuSection').value;
        const category = document.getElementById('stuCategory').value;
        const qs = new URLSearchParams({ search, section, category }).toString();
        const data = await api(`/api/students?${qs}`);
        cachedStudents = data.students;
        document.getElementById('stuCountLabel').textContent = `Showing ${data.students.length} student(s)`;
        document.getElementById('studentsTableBody').innerHTML = data.students.map(s => `
            <tr class="cursor-pointer" onclick="openStudentProfile(${s.roll_no})">
                <td class="font-mono-code font-extrabold text-accent">#${s.roll_no}</td>
                <td>
                    <div class="flex items-center gap-2.5">
                        <span class="avatar-ring" style="background:${avatarStyle(s.roll_no)}">${getInitials(s.student_name)}</span>
                        <div>
                            <div class="font-bold text-heading">${esc(s.student_name)}</div>
                            <div class="text-[11px] text-sub">${s.app_count} application(s)</div>
                        </div>
                    </div>
                </td>
                <td><span class="badge badge-info">${esc(s.section)}</span></td>
                <td>
                    <span class="font-extrabold text-accent font-mono-code">${s.cgpa}</span>
                    <span class="text-xs text-sub">/ ${s.percentage}%</span>
                </td>
                <td class="font-bold text-heading font-mono-code">${s.annual_family_income ? fmtINR(s.annual_family_income) : '<span class="text-faint">Not set</span>'}</td>
                <td><span class="badge badge-cyan">${esc(s.category || 'N/A')}</span></td>
                <td class="font-mono-code text-xs text-sub">${esc(s.income_cert_no || '—')}</td>
                <td class="font-mono-code text-xs text-sub">
                    <div class="font-semibold text-heading">${esc(s.bank_account || '—')}</div>
                    <div class="text-[10px] text-faint">${esc(s.ifsc_code || '')}</div>
                </td>
                <td class="text-right whitespace-nowrap space-x-1" onclick="event.stopPropagation()">
                    <button onclick="openStudentProfile(${s.roll_no})" class="icon-btn" title="Inspect Profile"><i class="fa-solid fa-eye"></i></button>
                    <button onclick="openStudentModal(${s.roll_no})" class="icon-btn" title="Edit"><i class="fa-solid fa-pen"></i></button>
                    <button onclick="deleteStudent(${s.roll_no}, '${esc(s.student_name)}')" class="icon-btn icon-btn-danger" title="Delete"><i class="fa-solid fa-trash"></i></button>
                </td>
            </tr>`).join('') || `<tr><td colspan="9" class="text-center text-sub py-8">No students match this filter.</td></tr>`;
    } catch (e) {
        showToast(e.message, 'error');
    }
}

async function openStudentProfile(rollNo) {
    try {
        if (!cachedStudents.length) {
            cachedStudents = (await api('/api/students')).students;
        }
        let stu = cachedStudents.find(s => Number(s.roll_no) === Number(rollNo));
        if (!stu) {
            const fresh = (await api(`/api/students?search=${rollNo}`)).students;
            stu = fresh.find(s => Number(s.roll_no) === Number(rollNo));
        }
        if (!stu) return showToast(`Student #${rollNo} not found`, 'error');

        const eligData = await api(`/api/eligibility?roll_no=${rollNo}`);
        const matches = eligData.matches || [];

        const container = document.getElementById('profileDrawerContainer');
        container.innerHTML = `
            <div class="profile-drawer-panel p-6 flex flex-col justify-between">
                <div class="space-y-5">
                    <div class="flex items-start justify-between gap-3 pb-4 border-b border-blue-500/15">
                        <div class="flex items-center gap-3.5">
                            <div class="w-14 h-14 rounded-2xl flex items-center justify-center text-lg font-extrabold text-white shadow-lg" style="background:${avatarStyle(stu.roll_no)}">
                                ${getInitials(stu.student_name)}
                            </div>
                            <div>
                                <h3 class="text-lg font-extrabold text-heading">${esc(stu.student_name)}</h3>
                                <div class="flex flex-wrap items-center gap-1.5 mt-1">
                                    <span class="badge badge-info">Roll #${stu.roll_no}</span>
                                    <span class="badge badge-cyan">Section ${esc(stu.section)}</span>
                                    <span class="badge badge-approved">${esc(stu.category || 'General')}</span>
                                </div>
                            </div>
                        </div>
                        <button onclick="closeProfileDrawer()" class="btn-secondary !px-2.5 !py-1.5"><i class="fa-solid fa-xmark"></i></button>
                    </div>

                    <div class="grid grid-cols-2 gap-3">
                        <div class="p-4 rounded-2xl surface-soft">
                            <div class="text-[11px] font-bold text-sub">Academic CGPA</div>
                            <div class="text-2xl font-extrabold text-accent font-mono-code mt-1">${stu.cgpa} <span class="text-xs font-normal text-sub">/ 10</span></div>
                            <div class="progress-track mt-2">
                                <div class="progress-fill bg-gradient-to-r from-blue-700 to-sky-400" style="width:${Math.min(100, Number(stu.cgpa) * 10)}%"></div>
                            </div>
                        </div>
                        <div class="p-4 rounded-2xl surface-soft">
                            <div class="text-[11px] font-bold text-sub">Annual Family Income</div>
                            <div class="text-xl font-extrabold text-emerald-600 font-mono-code mt-1">${fmtINR(stu.annual_family_income)}</div>
                            <div class="text-[10px] text-sub mt-2 font-mono-code font-semibold">${esc(stu.income_cert_no || 'No Cert')}</div>
                        </div>
                    </div>

                    <div class="p-4 rounded-2xl surface-soft space-y-2 text-xs">
                        <div class="font-extrabold text-accent uppercase tracking-wider text-[10px]">Bank & DBT Verification (3NF Profile)</div>
                        <div class="flex justify-between"><span class="text-sub">Account Number</span><span class="font-mono-code text-heading font-bold">${esc(stu.bank_account || '—')}</span></div>
                        <div class="flex justify-between"><span class="text-sub">IFSC Code</span><span class="font-mono-code text-heading font-bold">${esc(stu.ifsc_code || '—')}</span></div>
                        <div class="flex justify-between"><span class="text-sub">Percentage Score</span><span class="font-mono-code text-heading font-bold">${stu.percentage}%</span></div>
                    </div>

                    <div class="space-y-2.5">
                        <div class="flex items-center justify-between">
                            <h4 class="text-xs font-extrabold uppercase tracking-wider text-sub">Live Eligible Scholarships (${matches.length})</h4>
                            <span class="text-[10px] font-mono-code text-accent font-bold">vw_eligible_matches</span>
                        </div>
                        ${matches.length ? matches.map(m => `
                            <div class="p-3.5 rounded-xl surface-soft flex items-center justify-between gap-3">
                                <div class="min-w-0">
                                    <div class="text-xs font-bold text-heading truncate">${esc(m.scheme_name)}</div>
                                    <div class="text-[11px] text-sub mt-0.5">${fmtINR(m.amount)} • Min CGPA ${m.min_cgpa}</div>
                                </div>
                                ${m.already_applied
                                    ? `<span class="badge badge-${m.application_status.toLowerCase()}">${esc(m.application_status)}</span>`
                                    : `<button onclick="quickApplyFromDrawer(${stu.roll_no}, ${m.scholarship_id})" class="btn-primary !py-1.5 !px-3 text-xs shrink-0">Apply</button>`}
                            </div>
                        `).join('') : `<div class="p-4 rounded-xl surface-soft text-xs text-sub text-center">No matching scholarship cutoffs for this student's current CGPA & income.</div>`}
                    </div>
                </div>

                <div class="pt-5 mt-6 border-t border-blue-500/15 flex items-center justify-between gap-2">
                    <button onclick="closeProfileDrawer(); openStudentModal(${stu.roll_no});" class="btn-secondary flex-1 text-xs"><i class="fa-solid fa-pen mr-1.5"></i> Edit Record</button>
                    <button onclick="closeProfileDrawer(); deleteStudent(${stu.roll_no}, '${esc(stu.student_name)}');" class="px-3.5 py-2 rounded-xl bg-rose-500/10 hover:bg-rose-600 text-rose-600 hover:text-white border border-rose-500/30 text-xs font-bold transition"><i class="fa-solid fa-trash mr-1"></i> Delete</button>
                </div>
            </div>
        `;
        container.classList.remove('hidden');
    } catch (e) {
        showToast(e.message, 'error');
    }
}

function closeProfileDrawer() {
    const c = document.getElementById('profileDrawerContainer');
    c.classList.add('hidden');
    c.innerHTML = '';
}

async function quickApplyFromDrawer(rollNo, schemeId) {
    try {
        await api('/api/applications', {
            method: 'POST',
            body: JSON.stringify({ roll_no: rollNo, scholarship_id: schemeId, remarks: 'Applied from Student Profile Drawer' })
        });
        showToast(`Application created for Roll #${rollNo}!`, 'success');
        openStudentProfile(rollNo);
        if (currentTab === 'students') loadStudents();
    } catch (e) {
        showToast(e.message, 'error');
    }
}

async function loadScholarships() {
    try {
        const data = await api('/api/scholarships');
        cachedSchemes = data.scholarships;
        populateSchemeDropdowns();

        document.getElementById('schemesGrid').innerHTML = data.scholarships.map((sc, idx) => {
            const pct = Math.min(100, Math.round((sc.filled_slots / sc.total_slots) * 100));
            const barGrad = pct >= 90 ? 'from-rose-500 to-orange-400' : pct >= 60 ? 'from-blue-600 to-amber-400' : 'from-blue-800 via-blue-500 to-sky-400';
            return `
            <div class="glass-card glass-card-hover p-5 flex flex-col justify-between space-y-4 stagger-in" style="animation-delay:${idx * 65}ms;">
                <div class="kpi-accent-bar ${idx % 2 === 0 ? 'kpi-bar-royal' : 'kpi-bar-sky'}"></div>
                <div class="pt-1">
                    <div class="flex items-start justify-between gap-2">
                        <span class="badge badge-info">${esc(sc.provider_type)}</span>
                        <div class="flex gap-1.5">
                            <button onclick="openSchemeModal(${sc.scholarship_id})" class="icon-btn" title="Edit"><i class="fa-solid fa-pen"></i></button>
                            <button onclick="deleteScheme(${sc.scholarship_id}, '${esc(sc.scheme_name)}')" class="icon-btn icon-btn-danger" title="Delete"><i class="fa-solid fa-trash"></i></button>
                        </div>
                    </div>
                    <h3 class="text-base font-extrabold text-heading mt-3">${esc(sc.scheme_name)}</h3>
                    <div class="text-2xl font-extrabold text-accent font-mono-code mt-1">${fmtINR(sc.amount)} <span class="text-xs font-sans font-semibold text-sub">/ student</span></div>
                </div>

                <div class="grid grid-cols-2 gap-2.5 text-xs surface-soft p-3.5 rounded-2xl">
                    <div>
                        <div class="text-faint font-semibold">Min CGPA</div>
                        <div class="font-extrabold text-accent font-mono-code mt-0.5">≥ ${sc.min_cgpa}</div>
                    </div>
                    <div>
                        <div class="text-faint font-semibold">Max Income</div>
                        <div class="font-extrabold text-heading font-mono-code mt-0.5">≤ ${fmtINR(sc.max_income)}</div>
                    </div>
                    <div>
                        <div class="text-faint font-semibold">Deadline</div>
                        <div class="font-bold text-sub font-mono-code mt-0.5">${fmtDate(sc.deadline)}</div>
                    </div>
                    <div>
                        <div class="text-faint font-semibold">Disbursed</div>
                        <div class="font-extrabold text-emerald-600 font-mono-code mt-0.5">${fmtINR(sc.total_disbursed)}</div>
                    </div>
                </div>

                <div>
                    <div class="flex justify-between text-xs mb-1.5">
                        <span class="text-sub font-semibold">Slots Filled (Trigger Managed)</span>
                        <span class="font-mono-code font-extrabold text-heading">${sc.filled_slots} / ${sc.total_slots}</span>
                    </div>
                    <div class="progress-track">
                        <div class="progress-fill bg-gradient-to-r ${barGrad}" style="width:${pct}%"></div>
                    </div>
                    <div class="mt-3 flex items-center justify-between text-[11px] text-sub font-semibold">
                        <span>Apps: ${sc.total_applications} (${sc.pending_count} pending)</span>
                        <button onclick="viewEligibleForScheme(${sc.scholarship_id})" class="text-accent hover:text-sky-accent font-extrabold">Check Eligible →</button>
                    </div>
                </div>
            </div>`;
        }).join('');
    } catch (e) {
        showToast(e.message, 'error');
    }
}

function populateSchemeDropdowns() {
    const sel = document.getElementById('eligScheme');
    if (!sel) return;
    const prev = sel.value;
    sel.innerHTML = `<option value="">All Scholarship Schemes</option>` +
        cachedSchemes.map(sc => `<option value="${sc.scholarship_id}">${esc(sc.scheme_name)} (CGPA ≥ ${sc.min_cgpa}, Inc ≤ ${fmtINR(sc.max_income)})</option>`).join('');
    sel.value = prev;
}

function viewEligibleForScheme(id) {
    switchTab('eligibility');
    setTimeout(() => {
        document.getElementById('eligScheme').value = String(id);
        loadEligibility();
    }, 60);
}

async function loadEligibility() {
    try {
        if (!cachedSchemes.length) {
            const scData = await api('/api/scholarships');
            cachedSchemes = scData.scholarships;
            populateSchemeDropdowns();
        }
        const scholarship_id = document.getElementById('eligScheme').value;
        const roll_no = document.getElementById('eligRoll').value;
        const section = document.getElementById('eligSection').value;
        const only_unapplied = document.getElementById('eligUnapplied').checked ? 'true' : '';
        const qs = new URLSearchParams({ scholarship_id, roll_no, section, only_unapplied }).toString();
        const data = await api(`/api/eligibility?${qs}`);

        document.getElementById('eligibilityCountBadge').textContent = `${data.matches.length} Eligible Matches`;
        document.getElementById('eligibilityBody').innerHTML = data.matches.map(m => `
            <tr>
                <td class="cursor-pointer" onclick="openStudentProfile(${m.roll_no})">
                    <div class="flex items-center gap-2.5">
                        <span class="avatar-ring" style="background:${avatarStyle(m.roll_no)}">${getInitials(m.student_name)}</span>
                        <div>
                            <div class="font-bold text-heading">#${m.roll_no} ${esc(m.student_name)}</div>
                            <div class="text-[11px] text-sub">Section ${esc(m.section)} • ${esc(m.category)}</div>
                        </div>
                    </div>
                </td>
                <td>
                    <span class="font-extrabold text-accent font-mono-code">${m.cgpa}</span>
                    <span class="text-xs text-sub">≥ ${m.min_cgpa}</span>
                </td>
                <td>
                    <span class="font-bold text-heading font-mono-code">${fmtINR(m.annual_family_income)}</span>
                    <div class="text-[10px] text-faint">Cap: ${fmtINR(m.max_income)}</div>
                </td>
                <td>
                    <div class="font-bold text-heading">${esc(m.scheme_name)}</div>
                    <div class="text-[11px] text-sub">${esc(m.provider_type)} • Slots: ${m.filled_slots}/${m.total_slots}</div>
                </td>
                <td class="font-extrabold text-emerald-600 font-mono-code">${fmtINR(m.amount)}</td>
                <td>
                    ${m.already_applied
                        ? `<span class="badge badge-${m.application_status.toLowerCase()}">${esc(m.application_status)}</span>`
                        : `<span class="badge badge-cyan">Eligible</span>`}
                </td>
                <td class="text-right">
                    ${m.already_applied
                        ? `<span class="text-xs text-faint font-semibold">Applied</span>`
                        : `<button onclick="quickApply(${m.roll_no}, ${m.scholarship_id})" class="btn-primary text-xs !py-1.5 !px-3.5">Apply Now</button>`}
                </td>
            </tr>`).join('') || `<tr><td colspan="7" class="text-center text-sub py-8">No eligible matches for selected criteria.</td></tr>`;
    } catch (e) {
        showToast(e.message, 'error');
    }
}

async function quickApply(roll_no, scholarship_id) {
    try {
        await api('/api/applications', {
            method: 'POST',
            body: JSON.stringify({ roll_no, scholarship_id, remarks: 'Auto-matched via Eligibility Engine' })
        });
        showToast(`Application created for Roll #${roll_no}!`, 'success');
        loadEligibility();
    } catch (e) {
        showToast(e.message, 'error');
    }
}

function setAppFilter(btn, status) {
    appStatusFilter = status;
    document.querySelectorAll('.app-filter-btn').forEach(b => {
        b.className = 'app-filter-btn px-3.5 py-1.5 rounded-lg text-xs font-bold text-sub hover:text-heading transition';
    });
    btn.className = 'app-filter-btn px-3.5 py-1.5 rounded-lg text-xs font-bold filter-pill-active';
    loadApplications();
}

async function loadApplications() {
    try {
        const search = document.getElementById('appSearch').value;
        const qs = new URLSearchParams({ status: appStatusFilter, search }).toString();
        const data = await api(`/api/applications?${qs}`);

        document.getElementById('applicationsBody').innerHTML = data.applications.map(a => {
            const stClass = a.status === 'Approved' ? 'badge-approved' : a.status === 'Pending' ? 'badge-pending' : 'badge-rejected';
            return `
            <tr>
                <td class="font-mono-code text-xs font-bold text-sub">#${a.application_id}</td>
                <td class="cursor-pointer" onclick="openStudentProfile(${a.roll_no})">
                    <div class="flex items-center gap-2.5">
                        <span class="avatar-ring" style="background:${avatarStyle(a.roll_no)}">${getInitials(a.student_name)}</span>
                        <div>
                            <div class="font-bold text-heading">Roll #${a.roll_no} • ${esc(a.student_name)}</div>
                            <div class="text-[11px] text-sub">Section ${esc(a.section)} • ${esc(a.category || '')}</div>
                        </div>
                    </div>
                </td>
                <td>
                    <div class="font-bold text-accent">${esc(a.scheme_name)}</div>
                    <div class="text-[11px] text-sub">${fmtINR(a.amount)} • Slots ${a.filled_slots}/${a.total_slots}</div>
                </td>
                <td class="text-xs font-mono-code">
                    <div class="text-accent font-extrabold">CGPA: ${a.cgpa}</div>
                    <div class="text-sub">${fmtINR(a.annual_family_income)}</div>
                </td>
                <td class="font-mono-code text-xs text-sub">${fmtDate(a.applied_date)}</td>
                <td>
                    <span class="badge ${stClass}">${esc(a.status)}</span>
                    ${a.disbursement_id ? `<div class="text-[10px] text-emerald-600 font-bold mt-1"><i class="fa-solid fa-check-circle"></i> Disbursed</div>` : ''}
                </td>
                <td class="text-right whitespace-nowrap space-x-1.5">
                    ${a.status !== 'Approved' ? `<button onclick="updateAppStatus(${a.application_id}, 'Approved')" class="px-3 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-600 text-emerald-700 hover:text-white border border-emerald-500/35 text-xs font-bold transition">Approve</button>` : ''}
                    ${a.status !== 'Rejected' && !a.disbursement_id ? `<button onclick="updateAppStatus(${a.application_id}, 'Rejected')" class="px-3 py-1.5 rounded-lg bg-amber-500/15 hover:bg-amber-500 text-amber-700 hover:text-white border border-amber-500/35 text-xs font-bold transition">Reject</button>` : ''}
                    <button onclick="deleteApp(${a.application_id})" class="icon-btn icon-btn-danger" title="Delete"><i class="fa-solid fa-trash"></i></button>
                </td>
            </tr>`;
        }).join('') || `<tr><td colspan="7" class="text-center text-sub py-8">No applications found.</td></tr>`;
    } catch (e) {
        showToast(e.message, 'error');
    }
}

async function updateAppStatus(id, status) {
    try {
        await api(`/api/applications/${id}/status`, {
            method: 'PATCH',
            body: JSON.stringify({ status, remarks: `Marked ${status} by Scholarship Committee` })
        });
        if (status === 'Approved') launchConfetti();
        showToast(`Application #${id} marked ${status}. Slot trigger synced!`, 'success');
        loadApplications();
    } catch (e) {
        showToast(e.message, 'error');
    }
}

async function deleteApp(id) {
    if (!confirm(`Delete Application #${id}?`)) return;
    try {
        await api(`/api/applications/${id}`, { method: 'DELETE' });
        showToast(`Application #${id} deleted.`, 'info');
        loadApplications();
    } catch (e) {
        showToast(e.message, 'error');
    }
}

async function loadDisbursements() {
    try {
        const data = await api('/api/disbursements');
        cachedDisbursements = data.ledger;
        document.getElementById('pendingPayoutCount').textContent = `${data.pendingPayouts.length} Awaiting Payout`;

        document.getElementById('pendingPayoutsBody').innerHTML = data.pendingPayouts.map(p => `
            <tr>
                <td class="font-mono-code text-xs font-extrabold text-accent">#${p.application_id}</td>
                <td>
                    <div class="font-bold text-heading">Roll #${p.roll_no} • ${esc(p.student_name)}</div>
                    <div class="text-[11px] text-sub">Section ${esc(p.section)}</div>
                </td>
                <td class="font-semibold text-heading">${esc(p.scheme_name)}</td>
                <td class="font-mono-code text-xs text-sub"><div class="font-semibold text-heading">${esc(p.bank_account)}</div><div class="text-[10px] text-faint">${esc(p.ifsc_code)}</div></td>
                <td class="font-extrabold text-emerald-600 font-mono-code">${fmtINR(p.amount)}</td>
                <td class="text-right">
                    <button onclick="openDisburseModal(${p.application_id}, '${esc(p.student_name)}', '${esc(p.scheme_name)}', ${p.amount})" class="btn-primary text-xs !py-1.5 !px-3.5">
                        <i class="fa-solid fa-paper-plane mr-1"></i> Release Funds
                    </button>
                </td>
            </tr>`).join('') || `<tr><td colspan="6" class="text-center text-sub py-6">All approved applications have been disbursed!</td></tr>`;

        document.getElementById('disbLedgerBody').innerHTML = data.ledger.map(d => `
            <tr>
                <td class="font-mono-code text-xs font-bold text-accent">${esc(d.transaction_ref)}</td>
                <td>
                    <div class="font-bold text-heading">Roll #${d.roll_no} • ${esc(d.student_name)}</div>
                    <div class="text-[11px] text-sub">Section ${esc(d.section)}</div>
                </td>
                <td class="text-xs font-semibold text-heading">${esc(d.scheme_name)}</td>
                <td class="font-mono-code text-xs text-sub"><div>${esc(d.bank_account)}</div><div class="text-[10px] text-faint">${esc(d.ifsc_code)}</div></td>
                <td><span class="badge badge-cyan">${esc(d.payment_mode)}</span></td>
                <td class="font-mono-code text-xs text-sub">${fmtDate(d.payment_date)}</td>
                <td class="text-right whitespace-nowrap">
                    <span class="font-extrabold text-emerald-600 font-mono-code mr-2.5">${fmtINR(d.amount_paid)}</span>
                    <button onclick="openReceiptModal(${d.disbursement_id})" class="btn-secondary !py-1 !px-2.5 text-xs"><i class="fa-solid fa-receipt mr-1 text-accent"></i>Receipt</button>
                </td>
            </tr>`).join('');
    } catch (e) {
        showToast(e.message, 'error');
    }
}

function openReceiptModal(disbId) {
    const d = cachedDisbursements.find(x => Number(x.disbursement_id) === Number(disbId));
    if (!d) return;
    openModal(`
        <div class="flex items-center justify-between pb-3 mb-4 border-b border-blue-500/15 no-print">
            <h3 class="text-base font-extrabold text-heading"><i class="fa-solid fa-file-invoice text-accent mr-2"></i>Official Disbursement Voucher</h3>
            <div class="flex items-center gap-2">
                <button onclick="window.print()" class="btn-primary text-xs !py-1.5 !px-3"><i class="fa-solid fa-print mr-1.5"></i> Print / Save PDF</button>
                <button onclick="closeModal()" class="btn-secondary !px-2.5 !py-1.5"><i class="fa-solid fa-xmark"></i></button>
            </div>
        </div>
        <div id="receiptPrintArea" class="receipt-paper space-y-5">
            <div class="flex items-start justify-between border-b-2 border-blue-950 pb-4">
                <div>
                    <div class="text-lg font-extrabold tracking-tight text-blue-950">SCHOLARFLOW FINANCIAL AID OFFICE</div>
                    <div class="text-xs text-slate-600 font-semibold">B.Tech CSE • DBMS Scholarship Management System (Group 8)</div>
                </div>
                <div class="receipt-stamp">DISBURSED • VERIFIED</div>
            </div>
            <div class="grid grid-cols-2 gap-3 text-xs">
                <div><span class="text-slate-500 block">UTR Transaction Ref</span><strong class="font-mono-code text-blue-950">${esc(d.transaction_ref)}</strong></div>
                <div class="text-right"><span class="text-slate-500 block">Payment Date</span><strong class="font-mono-code text-blue-950">${fmtDate(d.payment_date)}</strong></div>
                <div><span class="text-slate-500 block">Beneficiary Student</span><strong class="text-blue-950">${esc(d.student_name)} (Roll #${d.roll_no})</strong></div>
                <div class="text-right"><span class="text-slate-500 block">Section & App ID</span><strong class="text-blue-950">Section ${esc(d.section)} • App #${d.application_id}</strong></div>
            </div>
            <div class="p-4 rounded-xl bg-blue-50/70 border border-blue-200 space-y-2 text-xs">
                <div class="flex justify-between"><span class="text-slate-600">Scholarship Scheme</span><strong class="text-blue-950">${esc(d.scheme_name)}</strong></div>
                <div class="flex justify-between"><span class="text-slate-600">Provider Category</span><strong class="text-blue-950">${esc(d.provider_type)}</strong></div>
                <div class="flex justify-between"><span class="text-slate-600">Transfer Mode</span><strong class="text-blue-950">${esc(d.payment_mode)}</strong></div>
                <div class="flex justify-between"><span class="text-slate-600">Credited Account / IFSC</span><strong class="font-mono-code text-blue-950">${esc(d.bank_account)} / ${esc(d.ifsc_code)}</strong></div>
                <div class="pt-2 mt-2 border-t border-blue-200 flex justify-between items-center">
                    <span class="font-bold text-blue-950 text-sm">Total Amount Disbursed</span>
                    <span class="text-xl font-extrabold text-emerald-700 font-mono-code">${fmtINR(d.amount_paid)}</span>
                </div>
            </div>
            <div class="flex items-center justify-between text-[11px] text-slate-500 pt-2">
                <span>Generated directly from SQLite ACID Ledger (<code class="font-mono-code">disbursements</code>)</span>
                <span class="font-bold text-blue-950">Authorized E-Receipt</span>
            </div>
        </div>
    `);
}

function inspectTable(tableName) {
    const sql = `SELECT * FROM ${tableName} LIMIT 25;`;
    document.getElementById('sqlEditor').value = sql;
    runCustomSql();
}

function copyEditorSql() {
    navigator.clipboard?.writeText(document.getElementById('sqlEditor').value);
    showToast('SQL copied to clipboard!', 'info');
}

function copySqlText(text) {
    navigator.clipboard?.writeText(text);
    showToast('Query copied!', 'info');
}

async function runPreset(key) {
    try {
        const data = await api('/api/sql-lab/preset', {
            method: 'POST',
            body: JSON.stringify({ key })
        });
        document.getElementById('sqlEditor').value = data.sql;
        renderSqlLabResult(data.title, data.columns, data.rows, data._sql);
    } catch (e) {
        showToast(e.message, 'error');
    }
}

async function runCustomSql() {
    try {
        const sql = document.getElementById('sqlEditor').value;
        const data = await api('/api/sql-lab/run', {
            method: 'POST',
            body: JSON.stringify({ sql })
        });
        renderSqlLabResult('Live SQL Query Result', data.columns, data.rows, data._sql);
    } catch (e) {
        showToast(e.message, 'error');
        document.getElementById('sqlLabStatus').textContent = 'Error: ' + e.message;
    }
}

function renderSqlLabResult(title, columns, rows, meta) {
    document.getElementById('sqlResultTitle').textContent = title;
    document.getElementById('sqlResultMeta').textContent = `${rows.length} rows • ${meta.durationMs} ms`;
    document.getElementById('sqlLabStatus').textContent = `Executed successfully in ${meta.durationMs} ms (${rows.length} rows returned)`;

    if (!rows.length) {
        document.getElementById('sqlResultWrap').innerHTML = `<div class="p-8 text-center text-sub text-sm">Query executed successfully — 0 rows returned.</div>`;
        return;
    }
    const thead = columns.map(c => `<th>${esc(c)}</th>`).join('');
    const tbody = rows.map(r => `<tr>${columns.map(c => `<td class="font-mono-code text-xs">${esc(r[c] ?? 'NULL')}</td>`).join('')}</tr>`).join('');
    document.getElementById('sqlResultWrap').innerHTML = `<table class="data-table"><thead><tr>${thead}</tr></thead><tbody>${tbody}</tbody></table>`;
}

async function openSpotlight() {
    if (!cachedStudents.length) {
        try { cachedStudents = (await api('/api/students')).students; } catch (_) {}
    }
    if (!cachedSchemes.length) {
        try { cachedSchemes = (await api('/api/scholarships')).scholarships; } catch (_) {}
    }
    const sc = document.getElementById('spotlightContainer');
    sc.innerHTML = `
        <div class="spotlight-panel">
            <div class="px-4 py-3.5 border-b border-blue-500/15 flex items-center gap-3">
                <i class="fa-solid fa-magnifying-glass text-accent"></i>
                <input id="spotlightInput" type="text" autofocus placeholder="Search any of 80 students (name / roll), scheme, or tab..." class="flex-1 bg-transparent text-sm text-heading font-medium outline-none" oninput="renderSpotlightResults(this.value)">
                <kbd class="px-2 py-0.5 text-[10px] font-mono-code rounded surface-soft text-sub font-bold">ESC</kbd>
            </div>
            <div id="spotlightResults" class="max-h-[380px] overflow-y-auto p-2.5 space-y-1"></div>
        </div>
    `;
    sc.classList.remove('hidden');
    setTimeout(() => document.getElementById('spotlightInput')?.focus(), 20);
    renderSpotlightResults('');
}

function closeSpotlight() {
    const sc = document.getElementById('spotlightContainer');
    sc.classList.add('hidden');
    sc.innerHTML = '';
}

function renderSpotlightResults(q) {
    const query = (q || '').trim().toLowerCase();
    const items = [];

    const navActions = [
        { label: 'Executive Dashboard', sub: 'Jump to analytics & charts', icon: 'fa-chart-pie text-blue-600', action: () => switchTab('dashboard') },
        { label: '80-Student Registry', sub: 'Browse & edit student profiles', icon: 'fa-users text-sky-500', action: () => switchTab('students') },
        { label: 'Auto-Eligibility Engine', sub: 'Run multi-table SQL eligibility join', icon: 'fa-wand-magic-sparkles text-emerald-500', action: () => switchTab('eligibility') },
        { label: 'Applications Pipeline', sub: 'Approve or reject applications', icon: 'fa-file-signature text-blue-700', action: () => switchTab('applications') },
        { label: 'Disbursement Ledger', sub: 'Release funds & print receipts', icon: 'fa-indian-rupee-sign text-emerald-600', action: () => switchTab('disbursements') },
        { label: 'SQL Lab & 3NF ER Explorer', sub: 'Run viva SQL presets live', icon: 'fa-terminal text-sky-600', action: () => switchTab('sqllab') },
        { label: 'Submit New Application', sub: 'Quick action modal', icon: 'fa-plus text-blue-600', action: () => openApplyModal() },
        { label: 'Add New Student Record', sub: 'Transactional INSERT modal', icon: 'fa-user-plus text-sky-600', action: () => openStudentModal() }
    ];

    navActions.filter(a => !query || a.label.toLowerCase().includes(query) || a.sub.toLowerCase().includes(query))
        .slice(0, query ? 4 : 5)
        .forEach(a => items.push({ ...a, tag: 'Navigation' }));

    cachedStudents.filter(s => !query || s.student_name.toLowerCase().includes(query) || String(s.roll_no).includes(query))
        .slice(0, query ? 8 : 4)
        .forEach(s => items.push({
            label: `Roll #${s.roll_no} — ${s.student_name}`,
            sub: `Section ${s.section} • CGPA ${s.cgpa} • Income ${fmtINR(s.annual_family_income)}`,
            icon: 'fa-user-graduate text-sky-500',
            tag: 'Student',
            action: () => openStudentProfile(s.roll_no)
        }));

    cachedSchemes.filter(sc => !query || sc.scheme_name.toLowerCase().includes(query))
        .slice(0, query ? 4 : 2)
        .forEach(sc => items.push({
            label: sc.scheme_name,
            sub: `${fmtINR(sc.amount)} • Min CGPA ${sc.min_cgpa} • Slots ${sc.filled_slots}/${sc.total_slots}`,
            icon: 'fa-award text-blue-600',
            tag: 'Scheme',
            action: () => viewEligibleForScheme(sc.scholarship_id)
        }));

    window._spotlightActions = items.map(i => i.action);
    const wrap = document.getElementById('spotlightResults');
    if (!items.length) {
        wrap.innerHTML = `<div class="p-6 text-center text-xs text-sub">No matches for "${esc(q)}"</div>`;
        return;
    }
    wrap.innerHTML = items.map((item, idx) => `
        <button onclick="closeSpotlight(); window._spotlightActions[${idx}]();" class="w-full text-left px-3.5 py-2.5 rounded-xl hover:bg-sky-500/10 flex items-center justify-between gap-3 transition">
            <div class="flex items-center gap-3 min-w-0">
                <i class="fa-solid ${item.icon} w-4 text-center"></i>
                <div class="min-w-0">
                    <div class="text-xs font-bold text-heading truncate">${esc(item.label)}</div>
                    <div class="text-[11px] text-sub truncate">${esc(item.sub)}</div>
                </div>
            </div>
            <span class="badge badge-info !text-[10px] shrink-0">${item.tag}</span>
        </button>
    `).join('');
}

function closeModal() {
    const mc = document.getElementById('modalContainer');
    mc.classList.add('hidden');
    mc.innerHTML = '';
}

function openModal(html) {
    const mc = document.getElementById('modalContainer');
    mc.innerHTML = `<div class="modal-panel p-6">${html}</div>`;
    mc.classList.remove('hidden');
}

function openStudentModal(rollNo = null) {
    const existing = rollNo ? cachedStudents.find(s => Number(s.roll_no) === Number(rollNo)) : null;
    const isEdit = !!existing;
    openModal(`
        <div class="flex items-center justify-between pb-4 border-b border-blue-500/15">
            <h3 class="text-lg font-extrabold text-heading">${isEdit ? `Edit Student #${existing.roll_no}` : 'Add Student + Financial Profile'}</h3>
            <button onclick="closeModal()" class="btn-secondary !px-2.5 !py-1"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <form id="studentForm" class="mt-4 space-y-3.5">
            <div class="grid grid-cols-2 gap-3">
                <div>
                    <label class="text-xs font-bold text-sub">Roll No (PK)</label>
                    <input name="roll_no" type="number" required class="input-dark w-full mt-1" value="${existing ? existing.roll_no : ''}" ${isEdit ? 'readonly' : ''}>
                </div>
                <div>
                    <label class="text-xs font-bold text-sub">Section</label>
                    <select name="section" class="input-dark w-full mt-1">
                        ${['A','B','C','D'].map(sec => `<option value="${sec}" ${existing?.section === sec ? 'selected' : ''}>Section ${sec}</option>`).join('')}
                    </select>
                </div>
            </div>
            <div>
                <label class="text-xs font-bold text-sub">Student Name</label>
                <input name="student_name" required class="input-dark w-full mt-1" value="${esc(existing?.student_name || '')}">
            </div>
            <div class="grid grid-cols-2 gap-3">
                <div>
                    <label class="text-xs font-bold text-sub">CGPA (0–10)</label>
                    <input name="cgpa" type="number" step="0.01" min="0" max="10" required class="input-dark w-full mt-1" value="${existing?.cgpa || ''}">
                </div>
                <div>
                    <label class="text-xs font-bold text-sub">Percentage</label>
                    <input name="percentage" type="number" step="0.01" min="0" max="100" required class="input-dark w-full mt-1" value="${existing?.percentage || ''}">
                </div>
            </div>
            <div class="pt-2 border-t border-blue-500/15 text-xs font-extrabold text-accent uppercase tracking-wider">Financial Profile (3NF Extension)</div>
            <div class="grid grid-cols-2 gap-3">
                <div>
                    <label class="text-xs font-bold text-sub">Annual Family Income (₹)</label>
                    <input name="annual_family_income" type="number" min="0" required class="input-dark w-full mt-1" value="${existing?.annual_family_income || 250000}">
                </div>
                <div>
                    <label class="text-xs font-bold text-sub">Category</label>
                    <select name="category" class="input-dark w-full mt-1">
                        ${['General','OBC','EWS','SC','ST'].map(c => `<option value="${c}" ${existing?.category === c ? 'selected' : ''}>${c}</option>`).join('')}
                    </select>
                </div>
            </div>
            <div>
                <label class="text-xs font-bold text-sub">Income Certificate No (UNIQUE)</label>
                <input name="income_cert_no" required class="input-dark w-full mt-1 font-mono-code" value="${esc(existing?.income_cert_no || 'INC-UK-2026-0081')}">
            </div>
            <div class="grid grid-cols-2 gap-3">
                <div>
                    <label class="text-xs font-bold text-sub">Bank Account No</label>
                    <input name="bank_account" required class="input-dark w-full mt-1 font-mono-code" value="${esc(existing?.bank_account || '389012450081')}">
                </div>
                <div>
                    <label class="text-xs font-bold text-sub">IFSC Code</label>
                    <input name="ifsc_code" required class="input-dark w-full mt-1 font-mono-code" value="${esc(existing?.ifsc_code || 'PUNB0142800')}">
                </div>
            </div>
            <div class="flex justify-end gap-2.5 pt-3">
                <button type="button" onclick="closeModal()" class="btn-secondary">Cancel</button>
                <button type="submit" class="btn-primary">${isEdit ? 'Save Changes (Transaction)' : 'Create Student (Transaction)'}</button>
            </div>
        </form>
    `);

    document.getElementById('studentForm').onsubmit = async (e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.target).entries());
        try {
            if (isEdit) {
                await api(`/api/students/${existing.roll_no}`, { method: 'PUT', body: JSON.stringify(body) });
                showToast(`Updated Roll #${existing.roll_no} in college.db!`, 'success');
            } else {
                await api('/api/students', { method: 'POST', body: JSON.stringify(body) });
                showToast(`Inserted Roll #${body.roll_no} with financial profile!`, 'success');
            }
            closeModal();
            refreshCurrentTab();
        } catch (err) {
            showToast(err.message, 'error');
        }
    };
}

async function deleteStudent(rollNo, name) {
    if (!confirm(`Delete Roll #${rollNo} (${name})? Foreign key ON DELETE CASCADE will remove linked profile, applications, and disbursements.`)) return;
    try {
        await api(`/api/students/${rollNo}`, { method: 'DELETE' });
        showToast(`Deleted Roll #${rollNo} (ON DELETE CASCADE).`, 'info');
        refreshCurrentTab();
    } catch (e) {
        showToast(e.message, 'error');
    }
}

function openSchemeModal(id = null) {
    const existing = id ? cachedSchemes.find(s => Number(s.scholarship_id) === Number(id)) : null;
    const isEdit = !!existing;
    openModal(`
        <div class="flex items-center justify-between pb-4 border-b border-blue-500/15">
            <h3 class="text-lg font-extrabold text-heading">${isEdit ? 'Edit Scholarship Scheme' : 'Create Scholarship Scheme'}</h3>
            <button onclick="closeModal()" class="btn-secondary !px-2.5 !py-1"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <form id="schemeForm" class="mt-4 space-y-3.5">
            <div>
                <label class="text-xs font-bold text-sub">Scheme Name</label>
                <input name="scheme_name" required class="input-dark w-full mt-1" value="${esc(existing?.scheme_name || '')}">
            </div>
            <div class="grid grid-cols-2 gap-3">
                <div>
                    <label class="text-xs font-bold text-sub">Provider Type</label>
                    <select name="provider_type" class="input-dark w-full mt-1">
                        ${['Merit','Need-Based','Government','Sports/Special'].map(t => `<option value="${t}" ${existing?.provider_type === t ? 'selected' : ''}>${t}</option>`).join('')}
                    </select>
                </div>
                <div>
                    <label class="text-xs font-bold text-sub">Award Amount (₹)</label>
                    <input name="amount" type="number" min="1000" required class="input-dark w-full mt-1" value="${existing?.amount || 25000}">
                </div>
            </div>
            <div class="grid grid-cols-2 gap-3">
                <div>
                    <label class="text-xs font-bold text-sub">Minimum CGPA</label>
                    <input name="min_cgpa" type="number" step="0.01" min="0" max="10" required class="input-dark w-full mt-1" value="${existing?.min_cgpa || 7.5}">
                </div>
                <div>
                    <label class="text-xs font-bold text-sub">Maximum Family Income (₹)</label>
                    <input name="max_income" type="number" min="0" required class="input-dark w-full mt-1" value="${existing?.max_income || 400000}">
                </div>
            </div>
            <div class="grid grid-cols-2 gap-3">
                <div>
                    <label class="text-xs font-bold text-sub">Total Slots</label>
                    <input name="total_slots" type="number" min="1" required class="input-dark w-full mt-1" value="${existing?.total_slots || 10}">
                </div>
                <div>
                    <label class="text-xs font-bold text-sub">Deadline</label>
                    <input name="deadline" type="date" required class="input-dark w-full mt-1" value="${existing ? fmtDate(existing.deadline) : '2027-01-31'}">
                </div>
            </div>
            <div class="flex justify-end gap-2.5 pt-3">
                <button type="button" onclick="closeModal()" class="btn-secondary">Cancel</button>
                <button type="submit" class="btn-primary">${isEdit ? 'Update Scheme' : 'Create Scheme'}</button>
            </div>
        </form>
    `);

    document.getElementById('schemeForm').onsubmit = async (e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.target).entries());
        try {
            if (isEdit) {
                await api(`/api/scholarships/${existing.scholarship_id}`, { method: 'PUT', body: JSON.stringify(body) });
                showToast('Scholarship updated!', 'success');
            } else {
                await api('/api/scholarships', { method: 'POST', body: JSON.stringify(body) });
                showToast('New scholarship scheme added!', 'success');
            }
            closeModal();
            loadScholarships();
        } catch (err) {
            showToast(err.message, 'error');
        }
    };
}

async function deleteScheme(id, name) {
    if (!confirm(`Delete scheme "${name}"?`)) return;
    try {
        await api(`/api/scholarships/${id}`, { method: 'DELETE' });
        showToast('Scholarship scheme deleted.', 'info');
        loadScholarships();
    } catch (e) {
        showToast(e.message, 'error');
    }
}

async function openApplyModal() {
    try {
        if (!cachedStudents.length) cachedStudents = (await api('/api/students')).students;
        if (!cachedSchemes.length) cachedSchemes = (await api('/api/scholarships')).scholarships;
    } catch (e) {
        return showToast(e.message, 'error');
    }

    openModal(`
        <div class="flex items-center justify-between pb-4 border-b border-blue-500/15">
            <h3 class="text-lg font-extrabold text-heading">Submit Scholarship Application</h3>
            <button onclick="closeModal()" class="btn-secondary !px-2.5 !py-1"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <form id="applyForm" class="mt-4 space-y-4">
            <div>
                <label class="text-xs font-bold text-sub">Select Student (from 80-student database)</label>
                <select name="roll_no" required class="input-dark w-full mt-1">
                    ${cachedStudents.map(s => `<option value="${s.roll_no}">#${s.roll_no} ${esc(s.student_name)} (Sec ${s.section} | CGPA ${s.cgpa} | Inc ${fmtINR(s.annual_family_income)})</option>`).join('')}
                </select>
            </div>
            <div>
                <label class="text-xs font-bold text-sub">Select Scholarship Scheme</label>
                <select name="scholarship_id" required class="input-dark w-full mt-1">
                    ${cachedSchemes.map(sc => `<option value="${sc.scholarship_id}">${esc(sc.scheme_name)} (CGPA ≥ ${sc.min_cgpa}, Inc ≤ ${fmtINR(sc.max_income)}, ${fmtINR(sc.amount)})</option>`).join('')}
                </select>
            </div>
            <div>
                <label class="text-xs font-bold text-sub">Remarks</label>
                <input name="remarks" class="input-dark w-full mt-1" placeholder="e.g. Verified marksheet & income proof">
            </div>
            <div class="flex justify-end gap-2.5 pt-2">
                <button type="button" onclick="closeModal()" class="btn-secondary">Cancel</button>
                <button type="submit" class="btn-primary">Validate & Submit</button>
            </div>
        </form>
    `);

    document.getElementById('applyForm').onsubmit = async (e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.target).entries());
        try {
            await api('/api/applications', { method: 'POST', body: JSON.stringify(body) });
            showToast('Application submitted & validated against SQL cutoffs!', 'success');
            closeModal();
            refreshCurrentTab();
        } catch (err) {
            showToast(err.message, 'error');
        }
    };
}

function openDisburseModal(appId, studentName, schemeName, amount) {
    const autoRef = `UTR2026SCH${String(appId).padStart(4, '0')}${Math.floor(100 + Math.random() * 899)}`;
    openModal(`
        <div class="flex items-center justify-between pb-4 border-b border-blue-500/15">
            <h3 class="text-lg font-extrabold text-heading">Disburse Approved Scholarship</h3>
            <button onclick="closeModal()" class="btn-secondary !px-2.5 !py-1"><i class="fa-solid fa-xmark"></i></button>
        </div>
        <div class="mt-4 p-4 rounded-2xl surface-soft text-xs space-y-1">
            <div class="text-sub">Beneficiary: <strong class="text-heading">${esc(studentName)}</strong> (App #${appId})</div>
            <div class="text-sub">Scheme: <strong class="text-heading">${esc(schemeName)}</strong></div>
            <div class="text-accent text-xl font-extrabold font-mono-code pt-1">${fmtINR(amount)}</div>
        </div>
        <form id="disburseForm" class="mt-4 space-y-3.5">
            <div>
                <label class="text-xs font-bold text-sub">Payment Mode</label>
                <select name="payment_mode" class="input-dark w-full mt-1">
                    <option value="DBT">DBT (Direct Benefit Transfer)</option>
                    <option value="NEFT">NEFT</option>
                    <option value="RTGS">RTGS</option>
                    <option value="UPI">UPI</option>
                </select>
            </div>
            <div>
                <label class="text-xs font-bold text-sub">UTR / Transaction Reference (UNIQUE)</label>
                <input name="transaction_ref" required class="input-dark w-full mt-1 font-mono-code" value="${autoRef}">
            </div>
            <div class="flex justify-end gap-2.5 pt-2">
                <button type="button" onclick="closeModal()" class="btn-secondary">Cancel</button>
                <button type="submit" class="btn-primary">Execute ACID Transaction & Pay</button>
            </div>
        </form>
    `);

    document.getElementById('disburseForm').onsubmit = async (e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.target).entries());
        body.application_id = appId;
        try {
            await api('/api/disbursements', { method: 'POST', body: JSON.stringify(body) });
            launchConfetti();
            showToast(`Disbursed ${fmtINR(amount)} via ACID Transaction!`, 'success');
            closeModal();
            loadDisbursements();
        } catch (err) {
            showToast(err.message, 'error');
        }
    };
}

function downloadCSV(filename, headers, rows) {
    const csv = [headers.join(','), ...rows.map(r => r.map(v => `"${String(v ?? '').replace(/"/g, '""')}"`).join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    a.click();
}

function exportStudentsCSV() {
    downloadCSV('students_financial_profiles.csv',
        ['Roll_No','Student_Name','Section','CGPA','Percentage','Annual_Income','Category','Income_Cert','Bank_Account','IFSC'],
        cachedStudents.map(s => [s.roll_no, s.student_name, s.section, s.cgpa, s.percentage, s.annual_family_income, s.category, s.income_cert_no, s.bank_account, s.ifsc_code])
    );
}

function exportDisbursementsCSV() {
    downloadCSV('scholarship_disbursements_ledger.csv',
        ['UTR_Ref','Roll_No','Student_Name','Section','Scheme','Amount_Paid','Payment_Mode','Payment_Date'],
        cachedDisbursements.map(d => [d.transaction_ref, d.roll_no, d.student_name, d.section, d.scheme_name, d.amount_paid, d.payment_mode, fmtDate(d.payment_date)])
    );
}

function toggleSqlDrawer() {
    sqlDrawerOpen = !sqlDrawerOpen;
    document.getElementById('sqlDrawer').style.height = sqlDrawerOpen ? '290px' : '48px';
    document.getElementById('sqlDrawerChevron').className = sqlDrawerOpen
        ? 'fa-solid fa-chevron-down text-sky-300 text-xs'
        : 'fa-solid fa-chevron-up text-sky-300 text-xs';
}

async function refreshSqlLog() {
    try {
        const res = await fetch('/api/sql-log');
        const data = await res.json();
        if (!data.logs.length) return;
        const latest = data.logs[0];
        document.getElementById('latestSqlPreview').innerHTML = `<span class="text-sky-300 font-bold">[${esc(latest.label)}]</span> ${highlightSql(latest.sql)}`;
        document.getElementById('latestSqlTime').textContent = `${latest.durationMs} ms • ${latest.rowCount} rows`;
        document.getElementById('sqlLogCountBadge').textContent = `${data.logs.length} queries`;

        window._loggedSqls = data.logs.slice(0, 20).map(l => l.sql);
        document.getElementById('sqlHistoryList').innerHTML = data.logs.slice(0, 20).map((l, idx) => `
            <div class="p-3 rounded-xl bg-blue-950/70 border ${l.error ? 'border-rose-400/50' : 'border-sky-400/20'} text-xs">
                <div class="flex items-center justify-between gap-2 mb-1.5">
                    <span class="font-bold ${l.error ? 'text-rose-300' : 'text-sky-300'}">${esc(l.label)}</span>
                    <div class="flex items-center gap-2.5 shrink-0">
                        <span class="font-mono-code text-[11px] text-sky-200/75">${l.timestamp} • ${l.durationMs} ms • ${l.rowCount} rows</span>
                        <button onclick="copySqlText(window._loggedSqls[${idx}])" class="text-sky-300 hover:text-white" title="Copy SQL"><i class="fa-regular fa-copy"></i></button>
                    </div>
                </div>
                <div class="font-mono-code text-[11px] text-sky-50 break-all leading-relaxed">${highlightSql(l.sql)}</div>
                ${l.params.length ? `<div class="font-mono-code text-[10px] text-sky-300/75 mt-1">Params: ${esc(JSON.stringify(l.params))}</div>` : ''}
                ${l.error ? `<div class="text-[11px] text-rose-300 mt-1 font-bold">SQL Engine Error: ${esc(l.error)}</div>` : ''}
            </div>`).join('');
    } catch (_) {}
}

document.addEventListener('click', (e) => {
    const btn = e.target.closest('.btn-primary');
    if (!btn) return;
    const rect = btn.getBoundingClientRect();
    const d = Math.max(rect.width, rect.height);
    const circle = document.createElement('span');
    circle.className = 'ripple-circle';
    circle.style.width = circle.style.height = d + 'px';
    circle.style.left = (e.clientX - rect.left - d / 2) + 'px';
    circle.style.top = (e.clientY - rect.top - d / 2) + 'px';
    btn.appendChild(circle);
    setTimeout(() => circle.remove(), 600);
});

document.querySelectorAll('.nav-item').forEach(btn => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
});

document.getElementById('modalContainer').addEventListener('click', (e) => {
    if (e.target.id === 'modalContainer') closeModal();
});
document.getElementById('spotlightContainer').addEventListener('click', (e) => {
    if (e.target.id === 'spotlightContainer') closeSpotlight();
});
document.getElementById('profileDrawerContainer').addEventListener('click', (e) => {
    if (e.target.id === 'profileDrawerContainer') closeProfileDrawer();
});

document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        openSpotlight();
    } else if (e.key === 'Escape') {
        closeSpotlight();
        closeProfileDrawer();
        closeModal();
    }
});

setTheme(localStorage.getItem('scholarflow_azure_theme') || 'azure');
checkHealth();
loadDashboard();
