const BASE = "/api/plugin/signflow";
const TOKEN_FIELDS = ["SklandToken", "MiyousheToken", "CloudGenshinToken", "KuroToken", "TaygedoToken"];
const TOKEN_LABELS = {
  SklandToken: "森空岛", MiyousheToken: "米游社", CloudGenshinToken: "云原神",
  KuroToken: "库街区", TaygedoToken: "塔吉多",
};
let state = {
  accounts: [],
  games: [],
  notes: [],
  gacha: null,
  loginSession: "",
  locked: false,
  surface: "",
};

function toast(message, bad) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.style.borderColor = bad ? "var(--bad)" : "var(--line)";
  el.classList.add("show");
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => el.classList.remove("show"), bad ? 6000 : 3200);
}

// 宿主把同一个页面挂在多个入口下：设置页可以写，工具页签只读。只读时宿主
// 会直接拒掉非 GET/POST 请求（read_only），所以先把写操作禁用掉，避免用户
// 以为凭据已经存好了。
const READONLY_HINT = "当前是只读入口：请到「插件 → 设置 → 游戏社区」里填写凭据";
const ERROR_TEXT = {
  read_only: READONLY_HINT,
  busy: "插件正忙，请稍后重试",
  invalid_changes: "有内容没通过校验，请检查后重试",
  not_ready: "插件还没启用完成，请稍后重试",
  unavailable: "该功能当前不可用，请确认相关插件已启用",
  invalid_params: "请求参数不合法，请刷新页面后重试",
};

// 面板挂在沙箱 iframe 里，window.confirm 会被静默拦掉（恒返回 false），点按钮
// 跟没反应一样。改成两步确认：第一次点击把按钮换成「再点一次确认」，五秒内
// 再点才真正执行，超时自动复位。
function armConfirm(button, hint, execute) {
  if (!button) {
    execute();
    return;
  }
  if (button.dataset.armed === "1") {
    clearTimeout(button._armTimer);
    delete button.dataset.armed;
    button.textContent = button.dataset.label || "确定";
    execute();
    return;
  }
  button.dataset.label = button.textContent;
  button.dataset.armed = "1";
  button.textContent = "再点一次确认";
  toast(hint, true);
  clearTimeout(button._armTimer);
  button._armTimer = setTimeout(() => {
    delete button.dataset.armed;
    button.textContent = button.dataset.label;
  }, 5000);
}

function describeError(error) {
  const text = String((error && error.message) || error || "").trim();
  return ERROR_TEXT[text] || text || "请求失败";
}

function applyPanelState(next) {
  if (!next || typeof next !== "object") return;
  if (typeof next.surface === "string") state.surface = next.surface;
  const locked = next.locked === true;
  if (locked === state.locked) return;
  state.locked = locked;
  renderReadonlyNotice();
  renderAccounts();
}

function renderReadonlyNotice() {
  const notice = document.getElementById("readonly-notice");
  if (notice) {
    notice.hidden = !state.locked;
    notice.textContent = state.locked ? READONLY_HINT : "";
  }
  document.body.classList.toggle("readonly", state.locked);
  const create = document.getElementById("create-account");
  if (create) create.disabled = state.locked;
  const name = document.getElementById("new-name");
  if (name) name.readOnly = state.locked;
}

async function watchPanelState() {
  const panel = await bridge();
  if (!panel) return;
  if (typeof panel.getContext === "function") {
    try {
      applyPanelState(await panel.getContext());
    } catch (_) {
      // 拿不到面板状态时按只读处理：给一个看起来能写、实际会被宿主拒掉的
      // 界面，比直接说「去设置页填」更糟。
      applyPanelState({ locked: true });
      toast("无法确认当前入口的权限，已按只读模式打开", true);
    }
  }
  if (typeof panel.onStateChange === "function") {
    try {
      panel.onStateChange((next) => applyPanelState(next));
    } catch (_) {
      /* 旧宿主没有状态订阅，忽略即可 */
    }
  }
}

let panelBridge = null;

async function bridge() {
  if (panelBridge !== null) return panelBridge;
  try {
    panelBridge = typeof globalThis.connectPanel === "function" ? await globalThis.connectPanel() : false;
  } catch (_) {
    panelBridge = false;
  }
  document.documentElement.dataset.transport = panelBridge ? "panel" : "http";
  return panelBridge;
}

function unwrap(data) {
  if (data && data.code && data.code !== 200) throw new Error(data.message || `请求失败（${data.code}）`);
  if (data && data.status === "error") throw new Error(data.message || "请求失败");
  return data || {};
}

async function api(path, method = "GET", body) {
  const panel = await bridge();
  if (panel) {
    const result = await panel.request(method, path, body);
    const data = result && typeof result === "object" && "data" in result ? result.data : null;
    if (!result || result.ok === false) {
      const detail = (data && (data.message || data.detail)) || `请求失败（HTTP ${result ? result.status : "未知"}）`;
      throw new Error(detail);
    }
    return unwrap(data);
  }
  const init = { method, headers: {} };
  if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const response = await fetch(BASE + path, init);
  let data = null;
  try { data = await response.json(); } catch (_) { data = null; }
  if (!response.ok && data === null) throw new Error(`请求失败（HTTP ${response.status}）`);
  return unwrap(data);
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function statusTag(status) {
  if (status === "成功") return `<span class="tag ok">${esc(status)}</span>`;
  if (status === "已签到") return `<span class="tag">${esc(status)}</span>`;
  return `<span class="tag bad">${esc(status || "失败")}</span>`;
}

function renderAccounts() {
  const host = document.getElementById("account-list");
  if (!state.accounts.length) {
    host.innerHTML = state.locked
      ? `<div class="empty">还没有账号。${esc(READONLY_HINT)}</div>`
      : `<div class="empty">还没有账号，先新建一个。</div>`;
    return;
  }
  const ro = state.locked;
  host.innerHTML = state.accounts.map((account) => {
    const tags = TOKEN_FIELDS.map((field) => {
      const on = account.configured.includes(field);
      return `<span class="tag ${on ? "ok" : ""}">${TOKEN_LABELS[field]}</span>`;
    }).join("");
    return `
      <div class="card" data-uid="${esc(account.uid)}">
        <div class="title">
          <input type="text" class="acc-name" value="${esc(account.name)}" ${ro ? "readonly" : ""} />
          <label class="muted"><input type="checkbox" class="acc-enabled" ${account.enabled ? "checked" : ""} ${ro ? "disabled" : ""}/> 启用</label>
          <span class="grow"></span>
          <button class="btn acc-save" ${ro ? "disabled" : ""}>保存</button>
          <button class="btn acc-clear" ${ro || !account.configured.length ? "disabled" : ""}>清除凭据</button>
          <button class="btn danger acc-delete" ${ro ? "disabled" : ""}>删除</button>
        </div>
        <div class="muted" style="margin:6px 0">最近签到：${esc(account.lastSignedOn || "从未")} · UID ${esc(account.uid)}</div>
        <div>${tags}</div>
        <div class="token-grid">
          ${TOKEN_FIELDS.map((field) => `
            <label>${TOKEN_LABELS[field]}</label>
            <input type="text" class="token-input" data-field="${field}" placeholder="${account.configured.includes(field) ? "已配置，留空则不修改" : "粘贴凭据"}" ${ro ? "disabled" : ""} />
          `).join("")}
          <label>米游社设备 ID</label>
          <input type="text" class="device-id" placeholder="留空不修改" ${ro ? "disabled" : ""} />
          <label>米游社设备指纹</label>
          <input type="text" class="device-fp" placeholder="留空不修改" ${ro ? "disabled" : ""} />
        </div>
      </div>`;
  }).join("");

  host.querySelectorAll(".card").forEach((card) => {
    const uid = card.dataset.uid;
    card.querySelector(".acc-save").onclick = async () => {
      if (state.locked) return toast(READONLY_HINT, true);
      const tokens = {};
      card.querySelectorAll(".token-input").forEach((input) => {
        if (input.value.trim()) tokens[input.dataset.field] = input.value.trim();
      });
      const body = {
        name: card.querySelector(".acc-name").value.trim(),
        enabled: card.querySelector(".acc-enabled").checked,
        tokens,
      };
      const deviceId = card.querySelector(".device-id").value.trim();
      const deviceFp = card.querySelector(".device-fp").value.trim();
      if (deviceId) body.deviceId = deviceId;
      if (deviceFp) body.deviceFp = deviceFp;
      try {
        await api(`/accounts/${encodeURIComponent(uid)}`, "PATCH", body);
        toast("已保存");
        await loadAccounts();
      } catch (error) { toast(describeError(error), true); }
    };
    card.querySelector(".acc-clear").onclick = (event) => {
      if (state.locked) return toast(READONLY_HINT, true);
      const account = state.accounts.find((item) => item.uid === uid);
      const fields = (account && account.configured) || [];
      if (!fields.length) return toast("这个账号还没有已保存的凭据");
      const labels = fields.map((field) => TOKEN_LABELS[field] || field).join("、");
      armConfirm(
        event.currentTarget,
        `将清除已保存的凭据：${labels}。清除后需要重新粘贴。`,
        async () => {
          const tokens = {};
          fields.forEach((field) => { tokens[field] = ""; });
          try {
            await api(`/accounts/${encodeURIComponent(uid)}`, "PATCH", { tokens });
            toast("已清除凭据");
            await loadAccounts();
          } catch (error) { toast(describeError(error), true); }
        },
      );
    };
    card.querySelector(".acc-delete").onclick = (event) => {
      if (state.locked) return toast(READONLY_HINT, true);
      armConfirm(event.currentTarget, "删除后该账号的凭据也一并消失。", async () => {
        try {
          await api(`/accounts/${encodeURIComponent(uid)}`, "DELETE");
          toast("已删除");
          await loadAccounts();
        } catch (error) { toast(describeError(error), true); }
      });
    };
  });
  fillAccountSelects();
}

function fillAccountSelects() {
  const options = [`<option value="">选择账号</option>`].concat(
    state.accounts.map((account) => `<option value="${esc(account.uid)}">${esc(account.name)}</option>`),
  ).join("");
  ["gacha-account", "token-account"].forEach((id) => {
    const select = document.getElementById(id);
    const current = select.value;
    select.innerHTML = options;
    select.value = current;
  });
}

async function loadAccounts() {
  const data = await api("/accounts");
  state.accounts = data.accounts || [];
  renderAccounts();
}

function renderSignResults(results) {
  if (!results || !results.length) return `<div class="muted">暂无</div>`;
  return `<table><thead><tr><th>平台</th><th>账号</th><th>游戏</th><th>状态</th><th>奖励</th><th>说明</th></tr></thead><tbody>
    ${results.map((item) => `<tr>
      <td>${esc(item.platform)}</td><td>${esc(item.account)}</td><td>${esc(item.game)}</td>
      <td>${statusTag(item.status)}</td><td>${esc(item.reward || "-")}</td>
      <td class="muted">${esc(((item.details || []).map((d) => d.reason).filter(Boolean).join("；")) || item.reason || "")}</td>
    </tr>`).join("")}
  </tbody></table>`;
}

async function loadLastResult() {
  const data = await api("/sign/result");
  document.getElementById("last-result").innerHTML = data.finishedAt
    ? `完成于 ${esc(new Date(data.finishedAt).toLocaleString())}，共 ${(data.results || []).length} 条`
    : "尚未签到";
  if (data.results && data.results.length) {
    document.getElementById("sign-results").innerHTML = renderSignResults(data.results);
  }
}

const GAME_LABELS = {
  genshin: "原神",
  starrail: "崩坏：星穹铁道",
  zzz: "绝区零",
  wuthering: "鸣潮",
  arknights: "明日方舟",
  endfield: "明日方舟：终末地",
};

async function loadGames() {
  const data = await api("/gacha/games");
  // 后端契约是游戏标识列表（如 "arknights"），不是对象数组。
  state.games = data.games || [];
  document.getElementById("gacha-game").innerHTML = state.games
    .map((game) => `<option value="${esc(game)}">${esc(GAME_LABELS[game] || game)}</option>`).join("");
}

function renderGacha(data) {
  state.gacha = data;
  document.getElementById("gacha-summary").textContent =
    `共 ${data.total || 0} 条 · 角色 ${(data.players || []).length} 个 · 卡池 ${(data.pools || []).length} 个`;
  const pools = data.pools || [];
  document.getElementById("gacha-pools").innerHTML = pools.length
    ? `<div class="row">${pools.map((pool) => `<span class="tag">${esc(pool.name || pool.pool || "")} · ${pool.total ?? 0} 条 · 距上次六星 ${pool.pity ?? "-"}</span>`).join("")}</div>`
    : "暂无卡池统计";
  const records = data.data || [];
  document.getElementById("gacha-list").innerHTML = records.length
    ? `<table><thead><tr><th>时间</th><th>卡池</th><th>结果</th><th>角色</th></tr></thead><tbody>
        ${records.map((record) => `<tr>
          <td class="muted">${esc(record.time || record.gachaTs || "")}</td>
          <td>${esc(record.pool || record.poolName || "")}</td>
          <td>${esc(record.rarity ?? "")}</td>
          <td>${esc(record.name || record.charName || "")}</td>
        </tr>`).join("")}
      </tbody></table>`
    : "暂无记录";
}

function renderNotes(notes) {
  state.notes = notes;
  document.getElementById("notes-summary").textContent = `共 ${notes.length} 条`;
  const host = document.getElementById("notes-list");
  if (!notes.length) { host.innerHTML = `<div class="empty">没有查询到便笺。</div>`; return; }
  host.innerHTML = notes.map((note) => {
    const tasks = (note.tasks || []).map((task) =>
      `<div class="row"><span class="tag ${task.status === "完成" || task.done ? "ok" : ""}">${esc(task.name || task.title || "任务")}</span><span class="muted">${esc(task.status || task.progress || "")}</span></div>`).join("");
    const resources = (note.resources || []).map((res) =>
      `<span class="tag warn">${esc(res.name || "")}：${esc(res.value ?? "")}</span>`).join("");
    return `<div class="card">
      <div class="title">${esc(note.game || note.gameName || "便笺")}<span class="muted">${esc(note.account || note.name || "")}</span></div>
      <div style="margin-top:6px">${tasks || `<span class="muted">无任务</span>`}</div>
      <div style="margin-top:6px">${resources}</div>
    </div>`;
  }).join("");
}

document.getElementById("tabs").onclick = (event) => {
  const button = event.target.closest("button[data-tab]");
  if (!button) return;
  document.querySelectorAll("#tabs button").forEach((item) => item.classList.toggle("on", item === button));
  document.querySelectorAll("section").forEach((section) => section.classList.toggle("on", section.id === `tab-${button.dataset.tab}`));
  if (button.dataset.tab === "notes" && !state.notes.length) return;
};

document.getElementById("reload").onclick = () => location.reload();
document.getElementById("create-account").onclick = async () => {
  if (state.locked) return toast(READONLY_HINT, true);
  const name = document.getElementById("new-name").value.trim();
  try {
    await api("/accounts", "POST", { name });
    document.getElementById("new-name").value = "";
    toast("已新建");
    await loadAccounts();
  } catch (error) { toast(describeError(error), true); }
};
document.getElementById("run-sign").onclick = async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    const data = await api("/sign/run", "POST", { force: document.getElementById("force-sign").checked });
    document.getElementById("sign-results").innerHTML = renderSignResults(data.results);
    document.getElementById("last-result").textContent = data.results.length
      ? `本轮 ${data.results.length} 条：成功 ${data.signed}，跳过 ${data.skipped}，失败 ${data.failed}`
      : data.message || "本轮没有任何签到结果";
    toast(data.message || "签到完成", !data.results.length);
  } catch (error) { toast(describeError(error), true); }
  finally { button.disabled = false; }
};
document.getElementById("query-notes").onclick = async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    const data = await api("/notes/query", "POST", {});
    renderNotes(data.data || []);
  } catch (error) { toast(describeError(error), true); }
  finally { button.disabled = false; }
};
document.getElementById("query-gacha").onclick = async () => {
  try {
    const data = await api("/gacha/query", "POST", {
      game: document.getElementById("gacha-game").value,
      playerUid: document.getElementById("gacha-uid").value.trim(),
      pool: document.getElementById("gacha-pool").value.trim(),
      page: 1, pageSize: 50,
    });
    renderGacha(data);
  } catch (error) { toast(describeError(error), true); }
};
document.getElementById("fetch-gacha").onclick = async (event) => {
  const button = event.currentTarget;
  const accountUid = document.getElementById("gacha-account").value;
  const playerUid = document.getElementById("gacha-uid").value.trim();
  if (!accountUid || !playerUid) return toast("先选账号并填写游戏 UID", true);
  button.disabled = true;
  try {
    const data = await api("/gacha/fetch", "POST", {
      game: document.getElementById("gacha-game").value, accountUid, playerUid, maxPages: 100,
    });
    toast(`读取完成：新增 ${data.added} 条，共 ${data.fetched} 条` + (data.warnings?.length ? `\n${data.warnings.join("\n")}` : ""));
    document.getElementById("query-gacha").click();
  } catch (error) { toast(describeError(error), true); }
  finally { button.disabled = false; }
};
document.getElementById("query-token").onclick = async () => {
  try {
    const data = await api("/token/status", "POST", {});
    const rows = data.data || [];
    document.getElementById("token-list").innerHTML = rows.length
      ? `<table><thead><tr><th>账号</th><th>凭据</th></tr></thead><tbody>
          ${rows.map((row) => `<tr><td>${esc(row.name || row.account || row.uid)}</td>
            <td>${(row.fields || row.items || []).map((field) => {
              const name = field.field || field.name || field;
              const ok = field.configured ?? field.valid ?? true;
              return `<span class="tag ${ok ? "ok" : "bad"}">${esc(TOKEN_LABELS[name] || name)}</span>`;
            }).join("") || `<span class="muted">无</span>`}</td></tr>`).join("")}
        </tbody></table>`
      : `<div class="muted">没有可盘点的账号</div>`;
  } catch (error) { toast(describeError(error), true); }
};
document.getElementById("refresh-token").onclick = async () => {
  const accountUid = document.getElementById("token-account").value;
  if (!accountUid) return toast("先选择账号", true);
  try {
    const data = await api("/token/refresh", "POST", { accountUid });
    toast(data.message || "刷新完成");
    document.getElementById("query-token").click();
  } catch (error) { toast(describeError(error), true); }
};
document.getElementById("login-open").onclick = async () => {
  const phone = document.getElementById("login-phone").value.trim();
  const accountUid = document.getElementById("token-account").value;
  if (!accountUid) return toast("先选择账号", true);
  if (!/^1\d{10}$/.test(phone)) return toast("手机号格式不对", true);
  try {
    const data = await api("/token/login/open", "POST", { accountUid, phone });
    state.loginSession = data.sessionId;
    const sent = await api("/token/login/send", "POST", { sessionId: data.sessionId, automatic: true });
    document.getElementById("login-hint").textContent = sent.sent
      ? "验证码已发送，请查收短信"
      : (sent.message || "验证码未发出，请在设置里配置云码密钥或改用自动验证");
    toast(
      sent.sent
        ? (sent.message || "验证码已发送")
        : (sent.message || "验证码未发出"),
      !sent.sent,
    );
  } catch (error) { toast(describeError(error), true); }
};
document.getElementById("login-submit").onclick = async () => {
  const code = document.getElementById("login-code").value.trim();
  if (!state.loginSession) return toast("先发送验证码", true);
  try {
    await api("/token/login/submit", "POST", { sessionId: state.loginSession, code });
    toast("登录成功，凭据已写回账号");
    state.loginSession = "";
    await loadAccounts();
  } catch (error) { toast(describeError(error), true); }
};

(async function init() {
  await bridge();
  await watchPanelState();
  renderReadonlyNotice();
  try {
    await Promise.all([loadAccounts(), loadGames(), loadLastResult()]);
  } catch (error) { toast(describeError(error), true); }
})();
