// 前端短信登录竞态回归：A 取消后 B 用同一手机号发码，A 的迟到响应不能覆盖 B 的会话。
// 运行：node --test tests/test_panel_sms_race.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const panelSource = readFileSync(
  join(here, "..", "packages", "signflow", "src", "signflow", "ui", "panel.js"),
  "utf8",
);
const instrumentedPanelSource = panelSource.replace(
  "      onMounted(async () => {",
  `      globalThis.__SIGNFLOW_TEST_HOOK__({
        state: {
          accounts,
          managedUid,
          managedDraft,
          manageLogin,
          smsPhone,
          smsCode,
          smsSession,
          smsSessionUid,
          smsSessionPhone,
          smsSending,
          smsSubmitting,
          smsNotice,
          loginError,
        },
        openCredentialLogin,
        sendSmsLoginCode,
        submitSmsLogin,
        resetCredentialLogin,
        updateSmsPhone,
      });

      onMounted(async () => {`,
);
assert.notEqual(instrumentedPanelSource, panelSource, "panel.js 的测试注入点已变化");

function deferred() {
  let resolve;
  const promise = new Promise(done => { resolve = done; });
  return { promise, resolve };
}

function createHarness() {
  let captured = null;
  globalThis.__SIGNFLOW_TEST_HOOK__ = value => { captured = value; };
  globalThis.__AUTO_MAS_HOST__ = {
    vue: {
      computed: getter => ({ get value() { return getter(); } }),
      defineComponent: options => options,
      h: () => null,
      onMounted: () => {},
      ref: value => ({ value }),
    },
  };
  vm.runInThisContext(instrumentedPanelSource, { filename: "panel.js" });
  const component = globalThis.__AUTO_MAS_PLUGIN_MODULE__;
  assert.ok(component && typeof component.setup === "function");

  const requests = [];
  const openRequests = new Map();
  const notifications = [];
  const panel = {
    surface: "settings",
    locked: { value: false },
    busy: { value: false },
    t: key => key,
    notify: (level, message) => notifications.push({ level, message }),
    request: async (method, path, body) => {
      requests.push({ method, path, body });
      if (path === "/token/login/open") {
        const pending = deferred();
        openRequests.set(body.accountUid, pending);
        return pending.promise;
      }
      if (path === "/token/login/send") {
        return { ok: true, data: { sent: true, message: "sent" } };
      }
      if (path === "/token/login/submit") {
        return { ok: true, data: { message: "saved", uid: body.accountUid, field: "KuroToken" } };
      }
      if (path === "/accounts") return { ok: true, data: { accounts: [] } };
      if (path === "/metadata") return { ok: true, data: {} };
      if (path === "/sign/result") return { ok: true, data: {} };
      return { ok: true, data: {} };
    },
  };
  component.setup({ panel });
  assert.ok(captured, "panel test hook was not called");

  captured.state.accounts.value = [
    { uid: "a", name: "A", enabled: true, configured: [] },
    { uid: "b", name: "B", enabled: true, configured: [] },
  ];
  captured.state.managedDraft.value = { name: "A", tokens: {}, deviceId: "", deviceFp: "" };
  return { hook: captured, requests, openRequests, notifications };
}

function openSmsAs(harness, uid) {
  harness.hook.state.managedUid.value = uid;
  harness.hook.state.managedDraft.value = {
    name: uid.toUpperCase(),
    tokens: {},
    deviceId: "",
    deviceFp: "",
  };
  harness.hook.openCredentialLogin("KuroToken");
  harness.hook.updateSmsPhone("13800138000");
}

test("A 取消后 B 用同号发码，A 的迟到响应先回来也不能改写 B 的会话", async () => {
  const harness = createHarness();

  openSmsAs(harness, "a");
  const sendA = harness.hook.sendSmsLoginCode();
  harness.hook.resetCredentialLogin();

  openSmsAs(harness, "b");
  const sendB = harness.hook.sendSmsLoginCode();

  harness.openRequests.get("b").resolve({ ok: true, data: { sessionId: "session-b" } });
  await sendB;
  assert.equal(harness.hook.state.smsSession.value, "session-b");
  assert.equal(harness.hook.state.smsSessionUid.value, "b");

  harness.openRequests.get("a").resolve({ ok: true, data: { sessionId: "session-a" } });
  await sendA;
  assert.equal(harness.hook.state.smsSession.value, "session-b");
  assert.equal(harness.hook.state.smsSessionUid.value, "b");
  assert.equal(harness.hook.state.smsSessionPhone.value, "13800138000");

  harness.hook.state.smsCode.value = "123456";
  await harness.hook.submitSmsLogin();
  const submitted = harness.requests.find(item => item.path === "/token/login/submit");
  assert.equal(submitted.body.sessionId, "session-b");
  assert.equal(submitted.body.accountUid, "b");
});

test("A 的迟到响应先回来时保持 B 的发送中状态，且不写入 A 的会话", async () => {
  const harness = createHarness();

  openSmsAs(harness, "a");
  const sendA = harness.hook.sendSmsLoginCode();
  harness.hook.resetCredentialLogin();

  openSmsAs(harness, "b");
  const sendB = harness.hook.sendSmsLoginCode();
  assert.equal(harness.hook.state.smsSending.value, true);

  harness.openRequests.get("a").resolve({ ok: true, data: { sessionId: "session-a" } });
  await sendA;
  assert.equal(harness.hook.state.smsSession.value, "");
  assert.equal(harness.hook.state.smsSessionUid.value, "");
  assert.equal(harness.hook.state.smsSending.value, true);

  harness.openRequests.get("b").resolve({ ok: true, data: { sessionId: "session-b" } });
  await sendB;
  assert.equal(harness.hook.state.smsSession.value, "session-b");
  assert.equal(harness.hook.state.smsSending.value, false);
});

test("表单里的会话不属于当前账号时，前端拒绝提交", async () => {
  const harness = createHarness();
  openSmsAs(harness, "b");
  harness.hook.state.smsSession.value = "session-a";
  harness.hook.state.smsSessionUid.value = "a";
  harness.hook.state.smsSessionPhone.value = "13800138000";
  harness.hook.state.smsCode.value = "123456";

  await harness.hook.submitSmsLogin();
  assert.equal(harness.hook.state.loginError.value, "验证码会话已失效，请重新发送");
  assert.equal(harness.requests.some(item => item.path === "/token/login/submit"), false);
});
