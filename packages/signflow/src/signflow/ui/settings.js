/* SignFlow 游戏社区 —— 宿主原生设置面板（panelApi 2）。
 *
 * 宿主要求（frontend/src/plugins/hostRuntime.ts）：
 *   1. 经典脚本，不是 ESM；加载后读 globalThis.__AUTO_MAS_PLUGIN_MODULE__；
 *   2. 导出的必须是 Vue 组件，宿主 Vue 为 runtime-only，只能用 h() 渲染；
 *   3. 组件只收一个 panel 属性，数据一律经 panel.request 取本插件接口；
 *   4. manifest 里的 styles 由宿主注入，脚本不自己插样式。
 *
 * 这里不写死任何平台名与可用操作：平台清单来自 GET /metadata，
 * 配置字段来自 panel.groups，界面文案来自 panel.t("panel.*") 相对键。
 */
(function () {
  "use strict";

  var host = globalThis.__AUTO_MAS_HOST__ || {};
  var Vue = host.vue || {};
  var antd = host.antd || {};
  var dayjs = host.dayjs;

  if (typeof Vue.h !== "function" || typeof Vue.defineComponent !== "function") {
    // 宿主运行时缺失时不留白屏：导出一个空组件，宿主会走内置表单兜底。
    globalThis.__AUTO_MAS_PLUGIN_MODULE__ = function () {
      return null;
    };
    return;
  }

  var h = Vue.h;
  var ref = Vue.ref;
  var computed = Vue.computed;
  var watch = Vue.watch;
  var onMounted = Vue.onMounted;

  var UI = {
    Card: antd.Card || "section",
    Button: antd.Button || "button",
    Switch: antd.Switch || "input",
    Input: antd.Input || "input",
    InputNumber: antd.InputNumber || "input",
    Select: antd.Select || "select",
    Tag: antd.Tag || "span",
    Space: antd.Space || "span",
    Alert: antd.Alert || "div",
    Modal: antd.Modal || "div",
    Popconfirm: antd.Popconfirm || "span",
    Checkbox: antd.Checkbox || "input",
    Empty: antd.Empty || "div",
    Spin: antd.Spin || "div",
    Divider: antd.Divider || "hr",
    TimePicker: antd.TimePicker || null,
    DatePicker: antd.DatePicker || null,
    Segmented: antd.Segmented || null
  };

  /**
   * 给组件传子节点时统一包成插槽函数：数组直接当子节点会触发 Vue
   * "Non-function value encountered for default slot"，开发版会刷警告。
   */
  function hc(type, props, children) {
    if (typeof type === "string" || typeof children === "function" || children === undefined) {
      return h(type, props, children);
    }
    if (children !== null && typeof children === "object" && !Array.isArray(children)) {
      // 已经是插槽对象（如 { default: fn }），原样交给组件
      return h(type, props, children);
    }
    return h(type, props, {
      default: function () {
        return children;
      }
    });
  }

  var MASKED = "__AUTO_MAS_CONFIG_MASKED__";

  function asText(value) {
    return value === undefined || value === null ? "" : String(value);
  }

  function failure(error) {
    if (!error) return "";
    return asText(error.message) || asText(error);
  }

  /** 统一解包 panel.request 的 {ok,status,data}，把 error 信封转成异常。 */
  function unwrap(result) {
    var data = result && result.data;
    if (!result || !result.ok || !data) {
      throw new Error("HTTP " + asText(result && result.status));
    }
    if (typeof data === "object" && data.status === "error") {
      throw new Error(asText(data.message) || "HTTP " + asText(result.status));
    }
    return data;
  }

  function copyValues(next) {
    var copy = {};
    Object.keys(next || {}).forEach(function (group) {
      var bucket = next[group] || {};
      var fields = {};
      Object.keys(bucket).forEach(function (field) {
        fields[field] = bucket[field];
      });
      copy[group] = fields;
    });
    return copy;
  }

  var SignFlowPanel = Vue.defineComponent({
    name: "SignFlowPanel",
    props: { panel: { type: Object, required: true } },
    setup: function (props) {
      var panel = props.panel;

      var busy = ref("");
      var error = ref("");
      var metadata = ref(null);
      var accounts = ref([]);
      var selectedUid = ref("");
      var lastResult = ref({ finishedAt: null, results: [] });
      var tokenItems = ref({});
      var drafts = ref({});
      var renameDrafts = ref({});
      var values = ref({});
      // 宿主的原始值：判断「改了什么」和「改回来了」都以它为基准。
      var baseline = ref({});
      var dirty = ref({});
      var force = ref(false);
      var login = ref(null);

      var writable = computed(function () {
        return panel.locked.value !== true;
      });
      // 工具页（locked）只是改不了配置，签到、刷新凭据、短信登录都是 POST 动作，
      // 宿主放行，这里也不该跟着变灰。
      var canAct = computed(function () {
        return panel.busy.value !== true;
      });
      var groups = computed(function () {
        return panel.groups.value || [];
      });
      var platforms = computed(function () {
        return (metadata.value && metadata.value.credentials) || [];
      });
      var features = computed(function () {
        return (metadata.value && metadata.value.features) || {};
      });
      var selectedAccount = computed(function () {
        var uid = selectedUid.value;
        var found = null;
        accounts.value.forEach(function (item) {
          if (item.uid === uid) found = item;
        });
        return found;
      });
      var results = computed(function () {
        return (lastResult.value && lastResult.value.results) || [];
      });

      function t(key, params) {
        return panel.t(key, params);
      }

      /** 配置组与字段的文案走宿主 config 词表，缺词时退回字段名而不是露出键。 */
      function configLabel(key, fallback) {
        var message = panel.t(key);
        return message === key ? fallback : message;
      }

      function platformLabel(spec) {
        var message = panel.t(spec.labelKey);
        return message === spec.labelKey ? spec.platformId : message;
      }

      function targetLabels(spec) {
        return (spec.targets || []).map(function (target) {
          var message = panel.t(target.labelKey);
          return message === target.labelKey ? target.targetId : message;
        });
      }

      function request(method, path, body) {
        return panel.request(method, path, body).then(unwrap);
      }

      function snapshotConfig() {
        baseline.value = copyValues(panel.values.value || {});
        values.value = copyValues(baseline.value);
        dirty.value = {};
      }

      function fieldValue(group, field) {
        var bucket = values.value[group];
        return bucket ? bucket[field] : undefined;
      }

      function splitKey(key) {
        var index = key.indexOf(".");
        return [key.slice(0, index), key.slice(index + 1)];
      }

      /** 配置里没填就是 null 或空串，比较改动时按同一个口径归一。 */
      function sameValue(left, right) {
        if (Object.is(left, right)) return true;
        var leftEmpty = left === undefined || left === null || left === "";
        var rightEmpty = right === undefined || right === null || right === "";
        return leftEmpty && rightEmpty;
      }

      function baselineValue(group, field) {
        var bucket = baseline.value[group];
        return bucket ? bucket[field] : undefined;
      }

      /** 改了又改回原值的不算改动，否则保存按钮会一直亮着，还会把原值重提交一次。 */
      function markDirty(key, group, field) {
        var next = {};
        Object.keys(dirty.value).forEach(function (name) {
          next[name] = true;
        });
        if (sameValue(fieldValue(group, field), baselineValue(group, field))) {
          delete next[key];
        } else {
          next[key] = true;
        }
        dirty.value = next;
      }

      function setFieldValue(group, field, value) {
        var nextValues = copyValues(values.value);
        var bucket = nextValues[group] || {};
        var nextBucket = {};
        Object.keys(bucket).forEach(function (name) {
          nextBucket[name] = bucket[name];
        });
        nextBucket[field] = value;
        nextValues[group] = nextBucket;
        values.value = nextValues;

        markDirty(group + "." + field, group, field);
      }

      /**
       * 宿主那份配置变了（切语言、切激活、动作执行后都会让 configRevision 加一）。
       * 基线跟着换，但用户没保存的草稿要留着：宿主的草稿编辑器本来就是刻意保留
       * 未提交改动的，这里一丢，输入框会跳回旧值、保存按钮也永远点不亮。
       */
      function refreshFromHost() {
        var next = copyValues(panel.values.value || {});
        var merged = copyValues(next);
        var nextDirty = {};
        Object.keys(dirty.value).forEach(function (key) {
          var pair = splitKey(key);
          var group = pair[0];
          var field = pair[1];
          var current = fieldValue(group, field);
          var clean = next[group] ? next[group][field] : undefined;
          if (current === undefined || sameValue(current, clean)) return;
          merged[group] = merged[group] || {};
          merged[group][field] = current;
          nextDirty[key] = true;
        });
        baseline.value = next;
        values.value = merged;
        dirty.value = nextDirty;
      }

      function credentialState(spec) {
        var account = selectedAccount.value;
        if (!account) return null;
        var list = tokenItems.value[account.uid] || [];
        var found = null;
        list.forEach(function (item) {
          if (item.field === spec.field) found = item;
        });
        if (found) return found;
        var configured = (account.configured || []).indexOf(spec.field) >= 0;
        return {
          field: spec.field,
          configured: configured,
          checked: false,
          valid: false,
          message: ""
        };
      }

      function stateLabel(item) {
        if (!item || !item.configured) return t("panel.state.missing");
        if (!item.checked) return t("panel.state.unchecked");
        return item.valid ? t("panel.state.valid") : t("panel.state.invalid");
      }

      function stateColor(item) {
        if (!item || !item.configured) return "default";
        if (!item.checked) return "blue";
        return item.valid ? "green" : "red";
      }

      function draftKey(uid, field) {
        return uid + ":" + field;
      }

      function draftOf(uid, field) {
        return drafts.value[draftKey(uid, field)] || "";
      }

      function setDraft(uid, field, value) {
        var next = {};
        Object.keys(drafts.value).forEach(function (key) {
          next[key] = drafts.value[key];
        });
        next[draftKey(uid, field)] = value;
        drafts.value = next;
      }

      function loadMetadata() {
        return request("GET", "/metadata").then(
          function (data) {
            metadata.value = data;
            error.value = "";
          },
          function (reason) {
            metadata.value = null;
            error.value = failure(reason);
          }
        );
      }

      function loadAccounts() {
        return request("GET", "/accounts").then(
          function (data) {
            accounts.value = data.accounts || [];
            if (!selectedUid.value && accounts.value.length) {
              selectedUid.value = accounts.value[0].uid;
            }
          },
          function (reason) {
            error.value = failure(reason);
          }
        );
      }

      function loadLastResult() {
        return request("GET", "/sign/result").then(
          function (data) {
            lastResult.value = data;
          },
          function () {
            lastResult.value = { finishedAt: null, results: [] };
          }
        );
      }

      function loadTokenStatus() {
        return request("POST", "/token/status", { accountIds: null }).then(
          function (data) {
            var map = {};
            (data.data || []).forEach(function (entry) {
              map[entry.uid] = entry.items || [];
            });
            tokenItems.value = map;
          },
          function () {
            // 附属插件未启用不是错误，凭据区退回「已配置/未配置」两态。
            tokenItems.value = {};
          }
        );
      }

      function reloadAll() {
        busy.value = "reload";
        return loadMetadata()
          .then(loadAccounts)
          .then(loadLastResult)
          .then(loadTokenStatus)
          .then(function () {
            busy.value = "";
          });
      }

      function saveConfig() {
        if (!writable.value) return;
        var changes = [];
        Object.keys(dirty.value).forEach(function (key) {
          var pair = splitKey(key);
          changes.push({
            group: pair[0],
            field: pair[1],
            value: fieldValue(pair[0], pair[1])
          });
        });
        if (!changes.length) {
          panel.notify("info", t("panel.notice.clean"));
          return;
        }
        busy.value = "save";
        panel.saveConfig(changes).then(
          function (result) {
            if (result && result.ok) {
              panel.notify("success", t("panel.notice.saved"));
              // 按刚提交的值更新基线，而不是等宿主回读：回读是异步的，这中间
              // 重建一遍 values 会把界面瞬间闪回旧值。
              var nextBaseline = copyValues(baseline.value);
              changes.forEach(function (change) {
                nextBaseline[change.group] = nextBaseline[change.group] || {};
                nextBaseline[change.group][change.field] = change.value;
              });
              baseline.value = nextBaseline;
              dirty.value = {};
            } else {
              panel.notify("error", (result && result.message) || t("panel.notice.saveFailed"));
            }
            busy.value = "";
          },
          function (reason) {
            panel.notify("error", failure(reason));
            busy.value = "";
          }
        );
      }

      function runSign() {
        busy.value = "sign";
        request("POST", "/sign/run", { force: force.value }).then(
          function (data) {
            lastResult.value = {
              finishedAt: new Date().toISOString(),
              results: data.results || []
            };
            panel.notify(data.failed ? "warning" : "success", asText(data.message));
            busy.value = "";
            loadAccounts();
            loadTokenStatus();
          },
          function (reason) {
            panel.notify("error", failure(reason));
            busy.value = "";
          }
        );
      }

      function createAccount() {
        request("POST", "/accounts", {}).then(
          function (data) {
            selectedUid.value = data.uid || "";
            panel.notify("success", t("panel.notice.created"));
            loadAccounts();
          },
          function (reason) {
            panel.notify("error", failure(reason));
          }
        );
      }

      function patchAccount(uid, body, message) {
        request("PATCH", "/accounts/" + encodeURIComponent(uid), body).then(
          function () {
            if (message) panel.notify("success", message);
            loadAccounts();
          },
          function (reason) {
            panel.notify("error", failure(reason));
            loadAccounts();
          }
        );
      }

      function renameValue(account) {
        return renameDrafts.value[account.uid] === undefined
          ? account.name
          : renameDrafts.value[account.uid];
      }

      function setRenameDraft(uid, value) {
        var next = {};
        Object.keys(renameDrafts.value).forEach(function (key) {
          next[key] = renameDrafts.value[key];
        });
        next[uid] = value;
        renameDrafts.value = next;
      }

      function commitRename(account) {
        var draft = renameDrafts.value[account.uid];
        if (draft === undefined) return;
        var name = asText(draft).trim();
        if (!name || name === account.name) {
          setRenameDraft(account.uid, account.name);
          return;
        }
        // 名称在失焦或回车时提交：逐字写库既费请求，也会让输入框被回读覆盖。
        patchAccount(account.uid, { name: name }, t("panel.notice.renamed"));
        setRenameDraft(account.uid, name);
      }

      function toggleAccount(account, enabled) {
        patchAccount(account.uid, { enabled: enabled === true });
      }

      function removeAccount(account) {
        request("DELETE", "/accounts/" + encodeURIComponent(account.uid)).then(
          function () {
            panel.notify("success", t("panel.notice.deleted"));
            if (selectedUid.value === account.uid) selectedUid.value = "";
            loadAccounts();
          },
          function (reason) {
            panel.notify("error", failure(reason));
          }
        );
      }

      function saveCredential(account, spec) {
        var value = draftOf(account.uid, spec.field);
        if (!value) {
          panel.notify("warning", t("panel.notice.credentialEmpty"));
          return;
        }
        busy.value = "credential";
        var tokens = {};
        tokens[spec.field] = value;
        request("PATCH", "/accounts/" + encodeURIComponent(account.uid), { tokens: tokens }).then(
          function () {
            setDraft(account.uid, spec.field, "");
            panel.notify("success", t("panel.notice.credentialSaved"));
            busy.value = "";
            loadAccounts();
            loadTokenStatus();
          },
          function (reason) {
            panel.notify("error", failure(reason));
            busy.value = "";
          }
        );
      }

      function refreshCredential(account, spec) {
        busy.value = "refresh";
        request("POST", "/token/refresh", {
          accountUid: account.uid,
          fields: [spec.field]
        }).then(
          function (data) {
            var failed = 0;
            (data.items || []).forEach(function (item) {
              if (!item.refreshed) failed += 1;
            });
            panel.notify(failed ? "warning" : "success", asText(data.message));
            busy.value = "";
            loadTokenStatus();
          },
          function (reason) {
            panel.notify("error", failure(reason));
            busy.value = "";
          }
        );
      }

      function openLogin(account, spec) {
        login.value = {
          uid: account.uid,
          field: spec.field,
          phone: "",
          sessionId: "",
          sessionPhone: "",
          stage: "phone",
          code: "",
          message: "",
          accountName: account.name
        };
      }

      function closeLogin() {
        login.value = null;
      }

      function updateLogin(patch) {
        if (!login.value) return;
        var next = {};
        Object.keys(login.value).forEach(function (key) {
          next[key] = login.value[key];
        });
        Object.keys(patch).forEach(function (key) {
          next[key] = patch[key];
        });
        login.value = next;
      }

      function sendLoginCode() {
        var current = login.value;
        if (!current) return;
        var phone = asText(current.phone).trim();
        if (phone.length !== 11) {
          panel.notify("warning", t("panel.login.phoneInvalid"));
          return;
        }
        updateLogin({ message: t("panel.login.sending") });
        // 换了手机号就得重开会话，否则验证码会发到上一个号码上。
        var reuse = current.sessionId && current.sessionPhone === phone;
        var opened = reuse
          ? Promise.resolve({ sessionId: current.sessionId })
          : request("POST", "/token/login/open", { accountUid: current.uid, phone: phone });
        opened
          .then(function (data) {
            var sessionId = asText(data.sessionId);
            if (!sessionId) throw new Error(t("panel.login.openFailed"));
            updateLogin({ sessionId: sessionId, sessionPhone: phone, stage: "code" });
            return request("POST", "/token/login/send", {
              sessionId: sessionId,
              automatic: true
            });
          })
          .then(
            function (data) {
              // 自动发码失败时宿主回 sent=false，要退回手机号步骤让用户重试。
              if (data && data.sent === false) {
                updateLogin({
                  sessionId: "",
                  sessionPhone: "",
                  stage: "phone",
                  message: asText(data.message) || t("panel.login.sentFailed")
                });
                return;
              }
              updateLogin({ message: asText(data.message) || t("panel.login.sent") });
            },
            function (reason) {
              updateLogin({ message: failure(reason) });
              panel.notify("error", failure(reason));
            }
          );
      }

      function submitLoginCode() {
        var current = login.value;
        if (!current) return;
        var code = asText(current.code).trim();
        if (!asText(current.sessionId)) {
          panel.notify("warning", t("panel.login.sessionExpired"));
          updateLogin({ stage: "phone", sessionId: "", sessionPhone: "" });
          return;
        }
        if (code.length !== 6) {
          panel.notify("warning", t("panel.login.codeInvalid"));
          return;
        }
        request("POST", "/token/login/submit", {
          sessionId: current.sessionId,
          code: code
        }).then(
          function (data) {
            panel.notify("success", asText(data.message) || t("panel.login.done"));
            login.value = null;
            loadAccounts();
            loadTokenStatus();
          },
          function (reason) {
            updateLogin({ message: failure(reason) });
            panel.notify("error", failure(reason));
          }
        );
      }

      function pad2(text) {
        return text.length < 2 ? "0" + text : text;
      }

      /** 把 6:30 这种手打的时刻补成 06:30：后端按 HH:MM 校验，不补存不进去。 */
      function normalizeClock(value) {
        var match = /^(\d{1,2}):(\d{1,2})$/.exec(asText(value).trim());
        if (!match) return value;
        var hours = parseInt(match[1], 10);
        var minutes = parseInt(match[2], 10);
        if (hours > 23 || minutes > 59) return value;
        return pad2(String(hours)) + ":" + pad2(String(minutes));
      }

      function numberValue(value) {
        if (value === undefined || value === null || value === "") return null;
        var parsed = typeof value === "number" ? value : Number(value);
        return isNaN(parsed) ? null : parsed;
      }

      /** 选项文案优先用宿主给的 label，其次按 <分组>.<字段>.option.<值> 取词表。 */
      function optionLabel(group, field, option) {
        if (option.label) return asText(option.label);
        var key = group + "." + field + ".option." + asText(option.value);
        var message = panel.t(key);
        return message === key ? asText(option.value) : message;
      }

      /** 字符串时刻转成 dayjs 才能喂给 Picker；缺 dayjs 或解析不了时返回 null。 */
      function toDayjs(value) {
        var pieces = asText(value).split(":");
        if (typeof dayjs !== "function" || pieces.length < 2) return null;
        var hours = parseInt(pieces[0], 10);
        var minutes = parseInt(pieces[1], 10);
        var seconds = pieces.length > 2 ? parseInt(pieces[2], 10) : 0;
        if (isNaN(hours) || isNaN(minutes) || isNaN(seconds)) return null;
        // 宿主没给 dayjs（或给了个不完整的壳）时退回文本框，不能在这里炸渲染
        var base = dayjs();
        if (!base || typeof base.hour !== "function") return null;
        return base.hour(hours).minute(minutes).second(seconds).millisecond(0);
      }

      /** 文本日期转 DatePicker 的值；空值或宿主缺 dayjs 时返回 null（显示占位）。 */
      function toDateValue(value) {
        var text = asText(value);
        if (!text || typeof dayjs !== "function") return null;
        var parsed = dayjs(text);
        if (!parsed || typeof parsed.format !== "function") return null;
        if (typeof parsed.isValid === "function" && !parsed.isValid()) return null;
        return parsed;
      }

      function renderPathField(group, field, hint, value, disabled) {
        var input = hc(UI.Input, {
          value: asText(value),
          disabled: disabled,
          "onUpdate:value": function (next) {
            setFieldValue(group, field, next);
          }
        });
        if (disabled || typeof panel.pickPath !== "function") return input;
        return h("div", { class: "sf-field__row" }, [
          input,
          hc(
            UI.Button,
            {
              size: "small",
              onClick: function () {
                panel
                  .pickPath({
                    mode: hint.path_kind === "directory" ? "folder" : "file",
                    defaultPath: asText(value) || undefined,
                    filters: hint.path_extensions
                      ? [{ name: t("panel.field.pathFilter"), extensions: hint.path_extensions }]
                      : undefined
                  })
                  .then(
                    function (picked) {
                      if (!picked || picked.cancelled || !picked.path) return;
                      setFieldValue(group, field, picked.path);
                    },
                    function (reason) {
                      panel.notify("error", failure(reason));
                    }
                  );
              }
            },
            function () {
              return t("panel.action.pickPath");
            }
          )
        ]);
      }

      /**
       * 通用字段渲染：宿主 ComponentHint 的 component 决定控件，触发器字段
       * （component 为 button）交给 panel.runAction，不走 saveConfig。
       */
      function renderField(group, hint) {
        var field = asText(hint.field);
        if (!field || hint.masked) return null;
        var key = group + "." + field;
        var label = configLabel(key + ".label", field);
        var disabled = panel.locked.value === true || hint.editable === false;
        var value = fieldValue(group, field);
        var component = asText(hint.component);
        var control = null;

        if (component === "button") {
          control = hc(
            UI.Button,
            {
              size: "small",
              disabled: disabled || hint.state === "busy",
              loading: hint.state === "busy",
              onClick: function () {
                panel.runAction(group, field).then(
                  function (outcome) {
                    if (outcome === "error") {
                      panel.notify("error", t("panel.notice.actionFailed"));
                    }
                  },
                  function (reason) {
                    panel.notify("error", failure(reason));
                  }
                );
              }
            },
            function () {
              return configLabel(key + ".action", field);
            }
          );
        } else if (hint.secret) {
          control = hc(UI.Input, {
            value: value === MASKED ? "" : asText(value),
            type: "password",
            autocomplete: "new-password",
            disabled: disabled,
            placeholder: value === MASKED ? t("panel.field.secretPlaceholder") : "",
            "onUpdate:value": function (next) {
              setFieldValue(group, field, next);
            }
          });
        } else if (component === "switch") {
          control = hc(UI.Switch, {
            checked: value === true,
            disabled: disabled,
            "onUpdate:checked": function (next) {
              setFieldValue(group, field, next === true);
            }
          });
        } else if (component === "number") {
          control = hc(UI.InputNumber, {
            value: numberValue(value),
            min: hint.min === undefined ? undefined : hint.min,
            max: hint.max === undefined ? undefined : hint.max,
            precision: hint.precision,
            step: hint.step,
            disabled: disabled,
            "onUpdate:value": function (next) {
              // 清空时 InputNumber 给 null：传 null 让用户真的清空，不要落成 0。
              setFieldValue(group, field, next === undefined ? null : next);
            }
          });
        } else if (component === "select" || component === "ref-select") {
          control = hc(UI.Select, {
            value: value,
            disabled: disabled,
            placeholder: t("panel.field.selectPlaceholder"),
            options: (hint.options || []).map(function (option) {
              return { value: option.value, label: optionLabel(group, field, option) };
            }),
            "onUpdate:value": function (next) {
              setFieldValue(group, field, next);
            }
          });
        } else if (component === "segmented" && UI.Segmented) {
          control = hc(UI.Segmented, {
            value: value,
            disabled: disabled,
            options: (hint.options || []).map(function (option) {
              return { value: option.value, label: optionLabel(group, field, option) };
            }),
            "onUpdate:value": function (next) {
              setFieldValue(group, field, next);
            }
          });
        } else if (component === "time" && UI.TimePicker && toDayjs(value)) {
          control = hc(UI.TimePicker, {
            value: toDayjs(value),
            format: hint.format === "hms" ? "HH:mm:ss" : "HH:mm",
            disabled: disabled,
            "onUpdate:value": function (next) {
              setFieldValue(group, field, next ? next.format("HH:mm:ss") : null);
            }
          });
        } else if (component === "date" || component === "datetime") {
          var dateValue = toDateValue(value);
          if (!UI.DatePicker || (!dateValue && asText(value))) {
            // 没有 DatePicker 或日期解析不了，退回文本框让用户照原样改
            control = hc(UI.Input, {
              value: asText(value),
              disabled: disabled,
              "onUpdate:value": function (next) {
                setFieldValue(group, field, next);
              }
            });
          } else {
            control = hc(UI.DatePicker, {
              value: dateValue,
              showTime: component === "datetime",
              disabled: disabled,
              "onUpdate:value": function (next) {
                setFieldValue(
                  group,
                  field,
                  next ? next.format(component === "datetime" ? "YYYY-MM-DDTHH:mm:ss" : "YYYY-MM-DD") : null
                );
              }
            });
          }
        } else if (component === "path") {
          control = renderPathField(group, field, hint, value, disabled);
        } else {
          control = hc(UI.Input, {
            value: asText(value),
            disabled: disabled,
            "onUpdate:value": function (next) {
              setFieldValue(group, field, next);
            },
            // 失焦只做格式纠正，不重新标脏：只聚焦再离开不该让保存按钮亮起来。
            onBlur: function () {
              var current = fieldValue(group, field);
              var normalized = normalizeClock(current);
              if (normalized !== current) setFieldValue(group, field, normalized);
            }
          });
        }

        return h("div", { class: "sf-field", key: key }, [
          h("label", { class: "sf-field__label" }, label),
          control,
          hint.description ? h("div", { class: "sf-field__hint" }, asText(hint.description)) : null,
          panel.fieldErrors.value && panel.fieldErrors.value[key]
            ? h("div", { class: "sf-field__error" }, asText(panel.fieldErrors.value[key]))
            : null
        ]);
      }

      function renderConfigCard() {
        // 工具页宿主给的是 locked:true + 空 groups，别渲染一张「暂无配置项」的空卡
        if (panel.locked.value === true && !groups.value.length) return null;
        var children = [];
        groups.value.forEach(function (group) {
          var hints = (group.hints || []).filter(function (hint) {
            return hint.field && !hint.masked;
          });
          if (!hints.length) return;
          children.push(
            h("div", { class: "sf-group", key: group.name }, [
              h("h3", { class: "sf-group__title" }, configLabel(group.name + ".label", group.name)),
              h(
                "div",
                { class: "sf-grid" },
                hints.map(function (hint) {
                  return renderField(group.name, hint);
                })
              )
            ])
          );
        });

        var dirtyCount = Object.keys(dirty.value).length;
        return hc(
          UI.Card,
          {
            class: "sf-card",
            title: t("panel.section.config"),
            extra: writable.value
              ? hc(
                  UI.Space,
                  {},
                  [
                    hc(
                      UI.Button,
                      {
                        type: "primary",
                        size: "small",
                        loading: busy.value === "save",
                        disabled: !dirtyCount,
                        onClick: saveConfig
                      },
                      function () {
                        return t("panel.action.save");
                      }
                    ),
                    hc(
                      UI.Button,
                      { size: "small", onClick: snapshotConfig, disabled: !dirtyCount },
                      function () {
                        return t("panel.action.reset");
                      }
                    )
                  ]
                )
              : hc(UI.Tag, {}, function () {
                  return t("panel.state.locked");
                })
          },
          function () {
            return children.length
              ? children
              : hc(UI.Empty, { description: t("panel.empty.config") });
          }
        );
      }

      function renderAccountRow(account) {
        var configured = (account.configured || []).length;
        var isSelected = selectedUid.value === account.uid;
        return h(
          "div",
          {
            class: "sf-account" + (isSelected ? " sf-account--active" : ""),
            key: account.uid,
            onClick: function () {
              selectedUid.value = account.uid;
            }
          },
          [
            h("div", { class: "sf-account__main" }, [
              writable.value
                ? hc(UI.Input, {
                    class: "sf-account__name",
                    value: renameValue(account),
                    placeholder: t("panel.field.name"),
                    onClick: function (event) {
                      event.stopPropagation();
                    },
                    "onUpdate:value": function (next) {
                      setRenameDraft(account.uid, next);
                    },
                    onBlur: function () {
                      commitRename(account);
                    },
                    onPressEnter: function () {
                      commitRename(account);
                    }
                  })
                : h("span", { class: "sf-account__name" }, account.name),
              h("span", { class: "sf-account__meta" }, [
                hc(UI.Tag, { color: configured ? "green" : "default" }, function () {
                  return t("panel.state.platformCount", {
                    count: configured,
                    total: platforms.value.length
                  });
                }),
                h("span", { class: "sf-account__date" }, asText(account.lastSignedOn) || t("panel.state.neverSigned"))
              ])
            ]),
            h("div", { class: "sf-account__actions" }, [
              hc(UI.Switch, {
                checked: account.enabled === true,
                disabled: !writable.value,
                "aria-label": t("panel.field.enabled"),
                "onUpdate:checked": function (next) {
                  toggleAccount(account, next === true);
                }
              }),
              writable.value
                ? hc(
                    UI.Popconfirm,
                    {
                      title: t("panel.confirm.deleteAccount"),
                      okText: t("panel.action.delete"),
                      cancelText: t("panel.action.cancel"),
                      onConfirm: function () {
                        removeAccount(account);
                      }
                    },
                    {
                      default: function () {
                        return hc(
                          UI.Button,
                          {
                            size: "small",
                            danger: true,
                            onClick: function (event) {
                              event.stopPropagation();
                            }
                          },
                          function () {
                            return t("panel.action.delete");
                          }
                        );
                      }
                    }
                  )
                : null
            ])
          ]
        );
      }

      function renderCredentialRow(account, spec) {
        var item = credentialState(spec);
        var actions = spec.actions || [];
        var configured = item && item.configured;
        var draft = draftOf(account.uid, spec.field);
        // 填凭据属于改配置（要写回去），刷新与短信登录是 POST 动作，只读面也能用。
        var disabled = !writable.value;
        var acting = !canAct.value;

        var controls = [
          h(
            "div",
            { class: "sf-credential__head" },
            [
              h("strong", { class: "sf-credential__name" }, platformLabel(spec)),
              hc(UI.Tag, { color: stateColor(item) }, function () {
                return stateLabel(item);
              }),
              h(
                "span",
                { class: "sf-credential__targets" },
                targetLabels(spec).join(" / ")
              )
            ]
          )
        ];

        if (actions.indexOf("refresh") >= 0) {
          controls.push(
            hc(
              UI.Button,
              {
                size: "small",
                disabled: acting || !configured || busy.value === "refresh",
                onClick: function () {
                  refreshCredential(account, spec);
                }
              },
              function () {
                return t("panel.action.refresh");
              }
            )
          );
        }
        if (actions.indexOf("sms_login") >= 0) {
          controls.push(
            hc(
              UI.Button,
              {
                size: "small",
                disabled: acting,
                onClick: function () {
                  openLogin(account, spec);
                }
              },
              function () {
                return t("panel.action.smsLogin");
              }
            )
          );
        }

        if (!disabled) {
          controls.push(
            hc(UI.Input, {
              class: "sf-credential__input",
              value: draft,
              type: "password",
              autocomplete: "new-password",
              placeholder: t("panel.field.credentialPlaceholder"),
              "onUpdate:value": function (next) {
                setDraft(account.uid, spec.field, next);
              }
            }),
            hc(
              UI.Button,
              {
                size: "small",
                type: "primary",
                disabled: !draft,
                loading: busy.value === "credential",
                onClick: function () {
                  saveCredential(account, spec);
                }
              },
              function () {
                return t("panel.action.saveCredential");
              }
            )
          );
        }

        return h(
          "div",
          { class: "sf-credential", key: account.uid + "-" + spec.platformId },
          controls
        );
      }

      function renderCredentials() {
        var account = selectedAccount.value;
        if (!account) return null;
        return h("div", { class: "sf-credentials" }, [
          h(
            "div",
            { class: "sf-credentials__title" },
            t("panel.section.credentials", { name: account.name })
          ),
          h(
            "div",
            { class: "sf-credentials__list" },
            platforms.value.map(function (spec) {
              return renderCredentialRow(account, spec);
            })
          )
        ]);
      }

      function renderAccountsCard() {
        var children = [
          h(
            "div",
            { class: "sf-accounts" },
            accounts.value.length
              ? accounts.value.map(renderAccountRow)
              : [hc(UI.Empty, { description: t("panel.empty.accounts") })]
          )
        ];
        if (writable.value) {
          children.push(
            h(
              "div",
              { class: "sf-accounts__footer" },
              hc(
                UI.Button,
                { size: "small", type: "dashed", onClick: createAccount },
                function () {
                  return t("panel.action.add");
                }
              )
            )
          );
        }
        children.push(renderCredentials());
        return hc(
          UI.Card,
          { class: "sf-card", title: t("panel.section.accounts") },
          function () {
            return children;
          }
        );
      }

      // 后端状态是中文串（成功/已签到/跳过/风控），这里映射成颜色 + 词表 id。
      var SIGN_STATES = {
        "成功": { id: "ok", color: "green" },
        "已签到": { id: "already", color: "blue" },
        "跳过": { id: "skipped", color: "default" },
        "风控": { id: "risked", color: "orange" }
      };

      function signState(status) {
        return SIGN_STATES[asText(status)] || { id: "unknown", color: "default" };
      }

      /** 有译文用译文，没译文（含未知状态）回落后端原文。 */
      function statusText(status) {
        var state = signState(status);
        var raw = asText(status);
        if (state.id === "unknown") return raw || t("panel.state.sign.unknown");
        var key = "panel.state.sign." + state.id;
        var message = panel.t(key);
        return message === key ? raw || key : message;
      }

      function renderSignResult(item, index) {
        var state = signState(item.status);
        var details = Array.isArray(item.details) ? item.details : [];
        var reward = asText(item.reward);
        var note = asText(item.reason) || (reward ? t("panel.sign.reward", { reward: reward }) : "");
        var game = asText(item.game) || asText(item.platform);
        return h("div", { class: "sf-result", key: index }, [
          h("div", { class: "sf-result__head" }, [
            h("span", { class: "sf-result__account" }, asText(item.account)),
            game ? h("span", { class: "sf-result__game" }, game) : null,
            hc(UI.Tag, { color: state.color }, function () {
              return statusText(item.status);
            }),
            note ? h("span", { class: "sf-result__message" }, note) : null
          ]),
          details.length
            ? h(
                "div",
                { class: "sf-result__details" },
                details.map(function (detail, detailIndex) {
                  var detailReward = asText(detail.reward);
                  var detailNote =
                    asText(detail.reason) || (detailReward ? t("panel.sign.reward", { reward: detailReward }) : "");
                  return h("div", { class: "sf-result__detail", key: detailIndex }, [
                    h("span", { class: "sf-result__detail-kind" }, asText(detail.kind)),
                    hc(UI.Tag, { color: signState(detail.status).color }, function () {
                      return statusText(detail.status);
                    }),
                    detailNote ? h("span", { class: "sf-result__message" }, detailNote) : null
                  ]);
                })
              )
            : null
        ]);
      }

      function renderSignCard() {
        var rows = results.value.map(renderSignResult);

        return hc(
          UI.Card,
          {
            class: "sf-card",
            title: t("panel.section.sign"),
            extra: canAct.value
              ? hc(
                  UI.Space,
                  {},
                  [
                    hc(UI.Checkbox, {
                      checked: force.value,
                      "onUpdate:checked": function (next) {
                        force.value = next === true;
                      }
                    }, function () {
                      return t("panel.action.force");
                    }),
                    hc(
                      UI.Button,
                      {
                        type: "primary",
                        size: "small",
                        disabled: !canAct.value,
                        loading: busy.value === "sign",
                        onClick: runSign
                      },
                      function () {
                        return t("panel.action.run");
                      }
                    )
                  ]
                )
              : null
          },
          function () {
            return [
              h(
                "div",
                { class: "sf-results__meta" },
                lastResult.value && lastResult.value.finishedAt
                  ? t("panel.sign.finishedAt", { time: asText(lastResult.value.finishedAt) })
                  : t("panel.sign.noRecord")
              ),
              rows.length ? rows : hc(UI.Empty, { description: t("panel.empty.results") })
            ];
          }
        );
      }

      function renderFeaturesCard() {
        var names = Object.keys(features.value);
        if (!names.length) return null;
        return hc(
          UI.Card,
          { class: "sf-card", title: t("panel.section.features") },
          function () {
            return h(
              "div",
              { class: "sf-features" },
              names.map(function (name) {
                var ready = features.value[name] === "ready";
                return h("div", { class: "sf-feature", key: name }, [
                  h("span", { class: "sf-feature__name" }, t("panel.feature." + name)),
                  hc(UI.Tag, { color: ready ? "green" : "default" }, function () {
                    return ready ? t("panel.state.ready") : t("panel.state.unavailable");
                  })
                ]);
              })
            );
          }
        );
      }

      function renderLoginModal() {
        var current = login.value;
        if (!current) return null;
        var children = [
          h("p", { class: "sf-login__hint" }, t("panel.login.hint")),
          hc(UI.Input, {
            value: current.phone,
            placeholder: t("panel.login.phone"),
            disabled: current.stage === "code",
            "onUpdate:value": function (next) {
              updateLogin({ phone: next });
            }
          }),
          current.stage === "code"
            ? hc(UI.Input, {
                class: "sf-login__code",
                value: current.code,
                placeholder: t("panel.login.code"),
                maxlength: 6,
                "onUpdate:value": function (next) {
                  updateLogin({ code: next });
                }
              })
            : null,
          current.message ? h("p", { class: "sf-login__message" }, current.message) : null
        ];
        return hc(
          UI.Modal,
          {
            open: true,
            title: t("panel.login.title", { name: current.accountName }),
            okText: current.stage === "code" ? t("panel.login.submit") : t("panel.login.send"),
            cancelText: t("panel.action.cancel"),
            okButtonProps: {
              disabled: current.stage === "code" && asText(current.code).length !== 6
            },
            onOk: function () {
              if (current.stage === "code") submitLoginCode();
              else sendLoginCode();
            },
            onCancel: closeLogin
          },
          function () {
            return children;
          }
        );
      }

      function renderHeader() {
        return h("div", { class: "sf-header" }, [
          h("div", {}, [
            h("h2", { class: "sf-header__title" }, t("panel.title")),
            h("p", { class: "sf-header__summary" }, t("panel.summary"))
          ]),
          hc(UI.Space, {}, [
            hc(
              UI.Button,
              { size: "small", loading: busy.value === "reload", onClick: reloadAll },
              function () {
                return t("panel.action.reload");
              }
            )
          ])
        ]);
      }

      // 宿主会在切语言/切激活/动作完成后推新配置：不能直接丢草稿，
      // 只把「宿主确实变了、用户又没动」的字段同步过来。
      watch(panel.configRevision, function () {
        refreshFromHost();
      });
      watch(panel.values, function () {
        refreshFromHost();
      });

      onMounted(function () {
        snapshotConfig();
        reloadAll();
      });

      return function () {
        var sections = [renderHeader()];
        if (error.value) {
          sections.push(
            hc(UI.Alert, {
              type: "warning",
              showIcon: true,
              message: error.value,
              class: "sf-alert"
            })
          );
        }
        if (panel.locked.value === true) {
          sections.push(
            hc(UI.Alert, {
              type: "info",
              showIcon: true,
              message: t("panel.tip.locked"),
              class: "sf-alert"
            })
          );
        }
        sections.push(renderConfigCard());
        sections.push(renderAccountsCard());
        sections.push(renderSignCard());
        sections.push(renderFeaturesCard());
        sections.push(renderLoginModal());
        return h("div", { class: "sf-panel" }, sections);
      };
    }
  });

  globalThis.__AUTO_MAS_PLUGIN_MODULE__ = SignFlowPanel;
})();
