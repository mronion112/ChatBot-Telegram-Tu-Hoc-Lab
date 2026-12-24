ADMIN_HTML = r"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Little Mary — Super Admin</title>
<style>
  :root { --blue:#1f4e6b; --line:#dceaf3; --soft:#f3f8fc; --bg:#f7fbfe; --muted:#667; --red:#b23b3b; --green:#1e6b36; --amber:#7a5b00; }
  * { box-sizing: border-box; }
  body { margin:0; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; background: var(--bg); color:#1d2b33; }
  header { background:#fff; border-bottom:1px solid var(--line); padding:14px 20px; display:flex; align-items:center; justify-content:space-between; }
  header h1 { margin:0; font-size:18px; color:var(--blue); }
  header .who { color:var(--muted); font-size:13px; }
  main { max-width:1100px; margin:0 auto; padding:20px; }
  .card { background:#fff; border:1px solid var(--line); border-radius:12px; padding:16px 18px; margin-bottom:16px; }
  .card h2 { margin:0 0 12px; font-size:15px; color:var(--blue); }
  .row { display:flex; gap:10px; flex-wrap:wrap; align-items:center; }
  button { background:var(--blue); color:#fff; border:0; border-radius:8px; padding:8px 12px; font-size:13px; cursor:pointer; }
  button.ghost { background:#fff; color:var(--blue); border:1px solid var(--line); }
  button.danger { background:var(--red); }
  input, select { border:1px solid var(--line); border-radius:8px; padding:7px 9px; font-size:13px; background:#fff; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th, td { text-align:left; padding:8px; border-bottom:1px solid var(--line); vertical-align:top; }
  th { color:var(--blue); background:var(--soft); font-weight:600; }
  .pill { display:inline-block; padding:2px 8px; border-radius:999px; font-size:12px; }
  .pill.ok { background:#e3f4e4; color:var(--green); }
  .pill.pending { background:#fff4d6; color:var(--amber); }
  .pill.failed { background:#fbe6e6; color:var(--red); }
  .stats { display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); gap:10px; }
  .stat { background:var(--soft); border-radius:10px; padding:12px; }
  .stat .n { font-size:22px; font-weight:700; color:var(--blue); }
  .stat .l { font-size:12px; color:var(--muted); }
  .login-wrap { max-width:380px; margin:60px auto; }
  .msg { font-size:13px; padding:8px 10px; border-radius:8px; margin-bottom:10px; display:none; }
  .msg.err { background:#fbe6e6; color:var(--red); display:block; }
  .msg.ok { background:#e3f4e4; color:var(--green); display:block; }
  .overlay { position:fixed; inset:0; background:rgba(20,40,60,.35); display:none; align-items:flex-start; justify-content:center; padding:30px 16px; overflow:auto; }
  .overlay.on { display:flex; }
  .modal { background:#fff; border-radius:12px; max-width:900px; width:100%; padding:18px; }
  .hidden { display:none; }
</style>
</head>
<body>
<header>
  <h1>🌟 Little Mary — Super Admin</h1>
  <div class="row"><span class="who" id="who"></span><button class="ghost hidden" id="logout">Đăng xuất</button></div>
</header>
<div class="login-wrap card" id="loginCard">
  <h2>Đăng nhập quản trị</h2>
  <div class="msg" id="loginMsg"></div>
  <div class="row" style="margin-bottom:10px"><input id="email" placeholder="Email" style="flex:1" /></div>
  <div class="row" style="margin-bottom:10px"><input id="password" type="password" placeholder="Mật khẩu" style="flex:1" /></div>
  <button id="loginBtn">Đăng nhập</button>
</div>
<main id="app" class="hidden">
  <div class="msg" id="msg"></div>
  <div class="card">
    <h2>Tổng quan</h2>
    <div class="stats" id="stats"></div>
    <div class="row" style="margin-top:12px">
      <button id="refreshBtn" class="ghost">🔄 Làm mới</button>
      <button id="seedBtn">🧪 Tạo mock data (3 lớp × 10 học viên)</button>
    </div>
  </div>
  <div class="card">
    <h2>Giáo viên</h2>
    <div class="row" style="margin-bottom:10px">
      <input id="tUserId" placeholder="Telegram numeric user ID" />
      <input id="tName" placeholder="Tên hiển thị (tùy chọn)" />
      <button id="addTeacherBtn">➕ Thêm giáo viên</button>
    </div>
    <table id="teachersTable"></table>
  </div>
  <div class="card">
    <h2>Lớp học & phân công</h2>
    <table id="classesTable"></table>
  </div>
  <div class="card">
    <h2>Đồng bộ Google Sheets</h2>
    <div class="row" style="margin-bottom:10px"><button class="ghost" id="retryAllBtn">🔁 Thử lại tất cả lỗi</button></div>
    <table id="syncTable"></table>
  </div>
  <div class="card">
    <h2>Lịch sử chuyển lớp</h2>
    <table id="transfersTable"></table>
  </div>
  <div class="card">
    <h2>Audit log quản trị</h2>
    <table id="auditTable"></table>
  </div>
  <div class="card">
    <h2>Super Admin</h2>
    <div class="row" style="margin-bottom:10px">
      <input id="adminEmail" placeholder="Email Super Admin" />
      <button id="addAdminBtn">➕ Thêm admin</button>
    </div>
    <table id="adminsTable"></table>
  </div>
</main>
<div class="overlay" id="overlay"><div class="modal"><div class="row" style="justify-content:space-between"><h2 id="panelTitle" style="margin:0">Chi tiết</h2><button class="ghost" id="closePanel">Đóng</button></div><div id="panelBody" style="margin-top:12px"></div></div></div>
<script>
const S = { config:null, token:null, user:null, teachers:[], classes:[] };
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function showMsg(text, kind){ const el=$('msg'); el.className = 'msg ' + (kind||''); el.textContent = text || ''; if(!text) el.className='msg'; }
function showLoginMsg(text){ const el=$('loginMsg'); el.className='msg err'; el.textContent=text; }

async function init(){
  try {
    const cfg = await fetch('/api/admin?action=config').then(r => r.json());
    S.config = cfg;
    if (!cfg.supabase_url || !cfg.supabase_publishable_key){ showLoginMsg('Thiếu SUPABASE_URL / SUPABASE_PUBLISHABLE_KEY trên server.'); return; }
  } catch(e){ showLoginMsg('Không đọc được cấu hình server.'); }
}

async function login(){
  const email = $('email').value.trim();
  const password = $('password').value;
  if(!email || !password){ showLoginMsg('Nhập email và mật khẩu.'); return; }
  const url = S.config.supabase_url.replace(/\/$/, '') + '/auth/v1/token?grant_type=password';
  const r = await fetch(url, { method:'POST', headers:{ 'apikey': S.config.supabase_publishable_key, 'Content-Type':'application/json' }, body: JSON.stringify({email, password}) });
  const data = await r.json().catch(()=>({}));
  if(!r.ok || !data.access_token){ showLoginMsg(data.error_description || data.msg || 'Đăng nhập thất bại.'); return; }
  S.token = data.access_token;
  S.user = { email };
  $('loginCard').classList.add('hidden');
  $('app').classList.remove('hidden');
  $('logout').classList.remove('hidden');
  $('who').textContent = email;
  await loadAll();
}

async function api(action, params={}, method='GET'){
  let url = '/api/admin'; let opts = { method, headers:{ 'Authorization':'Bearer ' + S.token } };
  if(method === 'GET'){
    const q = new URLSearchParams({ action, ...params });
    const r = await fetch(url + '?' + q.toString(), opts);
    const d = await r.json().catch(()=>({}));
    if(!r.ok){ throw new Error(d.error || ('HTTP ' + r.status)); }
    return d;
  }
  opts.headers['Content-Type'] = 'application/json';
  opts.body = JSON.stringify({ action, ...params });
  const r = await fetch(url, opts);
  const d = await r.json().catch(()=>({}));
  if(!r.ok){ throw new Error(d.error || ('HTTP ' + r.status)); }
  return d;
}

function syncPill(s){ const k = s || 'pending'; return '<span class="pill ' + (k==='ready'?'ok':k==='error'||k==='failed'?'failed':'pending') + '">' + esc(k) + '</span>'; }

async function loadAll(){
  try {
    const [ov, sync, tr, audit, adm] = await Promise.all([
      api('overview'), api('sync_status'), api('transfers'), api('audit'), api('admins')
    ]);
    S.teachers = ov.teachers || []; S.classes = ov.classes || [];
    const c = ov.counts || {};
    $('stats').innerHTML = [
      ['Lớp active', c.active_classes], ['Học viên active', c.active_students], ['Giáo viên active', c.active_teachers],
      ['Outbox chờ', c.outbox_pending], ['Outbox lỗi', c.outbox_failed], ['Tổng lớp', c.classes]
    ].map(([l,n]) => '<div class="stat"><div class="n">' + esc(n) + '</div><div class="l">' + esc(l) + '</div></div>').join('');
    renderTeachers(); renderClasses(); renderSync(sync); renderTransfers(tr.transfers||[]); renderAudit(audit.audit||[]); renderAdmins(adm.admins||[]);
  } catch(e){ showMsg(e.message, 'err'); }
}

function renderTeachers(){
  const rows = S.teachers.map(t => '<tr><td>' + esc(t.user_id) + '</td><td>' + esc(t.display_name||'') + '</td><td>' + (t.active?'Đang bật':'Đã tắt') + (t.is_mock?' (mock)':'') + '</td><td><button class="ghost" data-act="toggle_teacher" data-id="' + esc(t.user_id) + '" data-active="' + (t.active?'1':'0') + '">' + (t.active?'Tắt':'Bật') + '</button></td></tr>').join('');
  $('teachersTable').innerHTML = '<tr><th>Telegram ID</th><th>Tên</th><th>Trạng thái</th><th></th></tr>' + rows;
}

function renderClasses(){
  const opts = S.teachers.filter(t=>t.active).map(t => '<option value="' + esc(t.user_id) + '">' + esc(t.display_name||t.user_id) + ' (' + esc(t.user_id) + ')</option>').join('');
  const rows = S.classes.map(c => {
    const ts = (c.teachers||[]).map(t => esc(t.display_name||t.user_id) + ' <button class="ghost" data-act="unassign" data-class="' + esc(c.id) + '" data-teacher="' + esc(t.user_id) + '">Gỡ</button>').join('<br>') || '<span style="color:#889">Chưa có</span>';
    return '<tr><td>' + esc(c.name) + '<br><small>' + esc(c.sheet_name) + '</small></td><td>' + syncPill(c.sheet_sync_status) + '</td><td>' + ts + '</td>' +
      '<td><select data-assign-select="' + esc(c.id) + '">' + opts + '</select> <button class="ghost" data-act="assign" data-class="' + esc(c.id) + '">Gán</button></td>' +
      '<td><button class="ghost" data-act="roster" data-class="' + esc(c.id) + '">Xem roster</button></td></tr>';
  }).join('');
  $('classesTable').innerHTML = '<tr><th>Lớp</th><th>Sync Sheets</th><th>Giáo viên</th><th>Phân công</th><th></th></tr>' + rows;
}

function renderSync(sync){
  const all = [...(sync.failed||[]), ...(sync.pending||[])];
  const rows = all.slice(0,60).map(r => '<tr><td><small>' + esc(r.record_key) + '</small></td><td>' + esc(r.kind) + '</td><td>' + syncPill(r.status) + '</td><td>' + esc(r.attempts) + '</td><td>' + esc(r.last_error||'') + '</td><td><button class="ghost" data-act="retry" data-key="' + esc(r.record_key) + '">Thử lại</button></td></tr>').join('');
  $('syncTable').innerHTML = '<tr><th>Record Key</th><th>Kind</th><th>Trạng thái</th><th>Lần thử</th><th>Lỗi</th><th></th></tr>' + (rows || '<tr><td colspan="6">Không có bản ghi chờ/lỗi.</td></tr>');
}

function renderTransfers(list){
  const rows = list.map(r => '<tr><td>' + esc(r.transferred_at||'') + '</td><td>' + esc(r.display_name||r.user_id) + '</td><td>' + esc(r.from_class||'') + ' → ' + esc(r.to_class||'') + '</td><td>' + esc(r.performed_by) + '</td><td>' + esc(r.reason||'') + '</td></tr>').join('');
  $('transfersTable').innerHTML = '<tr><th>Thời gian</th><th>Học viên</th><th>Chuyển lớp</th><th>Người thực hiện</th><th>Lý do</th></tr>' + (rows || '<tr><td colspan="5">Chưa có lịch sử chuyển lớp.</td></tr>');
}

function renderAudit(list){
  const rows = list.map(r => '<tr><td>' + esc(r.created_at||'') + '</td><td>' + esc(r.admin_email||'') + '</td><td>' + esc(r.action) + '</td><td>' + esc(r.target||'') + '</td></tr>').join('');
  $('auditTable').innerHTML = '<tr><th>Thời gian</th><th>Admin</th><th>Hành động</th><th>Đối tượng</th></tr>' + (rows || '<tr><td colspan="4">Chưa có audit.</td></tr>');
}

function renderAdmins(list){
  const rows = list.map(a => '<tr><td>' + esc(a.email) + '</td><td>' + esc(a.role) + '</td><td>' + (a.active?'Đang bật':'Đã tắt') + '</td></tr>').join('');
  $('adminsTable').innerHTML = '<tr><th>Email</th><th>Vai trò</th><th>Trạng thái</th></tr>' + (rows || '<tr><td colspan="3">Chưa có trong bảng lm2_admins.</td></tr>');
}

async function openRoster(classId){
  try {
    const d = await api('roster', { class_id: classId });
    $('panelTitle').textContent = 'Roster — ' + d.class.name;
    const rows = (d.students||[]).map(s => '<tr><td>' + esc(s.display_name) + '</td><td>' + esc(s.username||'') + '</td><td>' + esc(s.cefr_level||'') + '</td><td>' + esc(s.knot||'') + '</td><td>' + esc(s.current_streak) + '/' + esc(s.longest_streak) + '</td><td>' + (s.is_mock?'mock':'') + '</td><td><button class="ghost" data-act="deactivate_student" data-id="' + esc(s.user_id) + '">Vô hiệu hóa</button></td></tr>').join('');
    const trs = (d.transfers||[]).map(t => '<tr><td>' + esc(t.transferred_at||'') + '</td><td>' + esc(t.user_id) + '</td><td>' + esc(t.from_class_id) + ' → ' + esc(t.to_class_id) + '</td><td>' + esc(t.performed_by) + '</td></tr>').join('');
    $('panelBody').innerHTML = '<table><tr><th>Học viên</th><th>Username</th><th>CEFR</th><th>Nút thắt</th><th>Streak</th><th></th><th></th></tr>' + (rows||'<tr><td colspan="7">Lớp trống.</td></tr>') + '</table>' +
      '<h3 style="color:#1f4e6b">Lịch sử chuyển lớp</h3><table><tr><th>Thời gian</th><th>User ID</th><th>Lớp</th><th>Người thực hiện</th></tr>' + (trs||'<tr><td colspan="4">Không có.</td></tr>') + '</table>';
    $('overlay').classList.add('on');
  } catch(e){ showMsg(e.message, 'err'); }
}

document.addEventListener('click', async (e) => {
  const el = e.target.closest('[data-act]');
  if(el){
    const act = el.dataset.act;
    try {
      if(act === 'toggle_teacher'){ await api('set_teacher_active', { user_id: Number(el.dataset.id), active: el.dataset.active !== '1' }, 'POST'); await loadAll(); }
      else if(act === 'assign'){ const sel = document.querySelector('[data-assign-select="' + el.dataset.class + '"]'); await api('assign_teacher', { class_id: Number(el.dataset.class), teacher_id: Number(sel.value) }, 'POST'); await loadAll(); }
      else if(act === 'unassign'){ await api('unassign_teacher', { class_id: Number(el.dataset.class), teacher_id: Number(el.dataset.teacher) }, 'POST'); await loadAll(); }
      else if(act === 'roster'){ await openRoster(Number(el.dataset.class)); }
      else if(act === 'deactivate_student'){ if(confirm('Vô hiệu hóa học viên này (không xóa lịch sử)?')){ await api('set_student_active', { user_id: Number(el.dataset.id), active: false }, 'POST'); showMsg('Đã vô hiệu hóa học viên.', 'ok'); await loadAll(); } }
      else if(act === 'retry'){ await api('retry_sync', { record_key: el.dataset.key }, 'POST'); showMsg('Đã đặt lại hàng đợi cho ' + el.dataset.key, 'ok'); await loadAll(); }
    } catch(err){ showMsg(err.message, 'err'); }
  }
});

$('loginBtn').onclick = login;
$('password').addEventListener('keydown', (e) => { if(e.key === 'Enter') login(); });
$('logout').onclick = () => { S.token=null; location.reload(); };
$('refreshBtn').onclick = () => loadAll();
$('seedBtn').onclick = async () => { try { showMsg('Đang tạo mock data...', 'ok'); const d = await api('seed_mock', {}, 'POST'); showMsg('Đã tạo mock: ' + JSON.stringify(d.result || d), 'ok'); await loadAll(); } catch(err){ showMsg(err.message, 'err'); } };
$('retryAllBtn').onclick = async () => { try { await api('retry_sync', {}, 'POST'); showMsg('Đã đặt lại toàn bộ lỗi sync.', 'ok'); await loadAll(); } catch(err){ showMsg(err.message, 'err'); } };
$('addTeacherBtn').onclick = async () => { try { await api('add_teacher', { user_id: Number($('tUserId').value), display_name: $('tName').value.trim() }, 'POST'); $('tUserId').value=''; $('tName').value=''; showMsg('Đã thêm giáo viên.', 'ok'); await loadAll(); } catch(err){ showMsg(err.message, 'err'); } };
$('addAdminBtn').onclick = async () => { try { await api('add_admin', { email: $('adminEmail').value.trim() }, 'POST'); $('adminEmail').value=''; showMsg('Đã thêm Super Admin.', 'ok'); await loadAll(); } catch(err){ showMsg(err.message, 'err'); } };
$('closePanel').onclick = () => $('overlay').classList.remove('on');
init();
</script>
</body>
</html>
"""
