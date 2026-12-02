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
    Divider: antd.Divider || "hr"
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
      var dirty = ref({});
      var force = ref(false);
      var login = ref(null);

      var writable = computed(function () {
        return panel.locked.value !== true;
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
        values.value = copyValues(panel.values.value || {});
        dirty.value = {};
      }

      function fieldValue(group, field) {
        var bucket = values.value[group];
        return bucket ? bucket[field] : undefined;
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

        var nextDirty = {};
        Object.keys(dirty.value).forEach(function (key) {
          nextDirty[key] = dirty.value[key];
        });
        nextDirty[group + "." + field] = true;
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
          var parts = key.split(".");
          var field = parts.pop();
          var group = parts.join(".");
          changes.push({ group: group, field: field, value: fieldValue(group, field) });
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
              snapshotConfig();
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
        var opened = current.sessionId
          ? Promise.resolve({ sessionId: current.sessionId })
          : request("POST", "/token/login/open", { accountUid: current.uid, phone: phone });
        opened
          .then(function (data) {
            var sessionId = asText(data.sessionId);
            updateLogin({ sessionId: sessionId, stage: "code" });
            return request("POST", "/token/login/send", {
              sessionId: sessionId,
              automatic: true
            });
          })
          .then(
            function (data) {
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

      /**
       * 通用字段渲染：宿主 ComponentHint 的 component/format 决定控件，
       * 触发器字段（有 state）交给 panel.runAction，不走 saveConfig。
       */
      function renderField(group, hint) {
        var field = asText(hint.field);
        if (!field || hint.masked) return null;
        var label = configLabel(group + "." + field + ".label", field);
        var disabled = panel.locked.value === true || hint.editable === false;
        var value = fieldValue(group, field);
        var control = null;

        if (hint.secret) {
          var secretValue = value === MASKED ? "" : asText(value);
          control = hc(UI.Input, {
            value: secretValue,
            type: "password",
            autocomplete: "new-password",
            disabled: disabled,
            placeholder: value === MASKED ? t("panel.field.secretPlaceholder") : "",
            "onUpdate:value": function (next) {
              setFieldValue(group, field, next);
            }
          });
        } else if (hint.component === "switch") {
          control = hc(UI.Switch, {
            checked: value === true,
            disabled: disabled,
            "onUpdate:checked": function (next) {
              setFieldValue(group, field, next === true);
            }
          });
        } else if (hint.component === "number") {
          control = hc(UI.InputNumber, {
            value: typeof value === "number" ? value : Number(value),
            min: hint.min === undefined ? undefined : hint.min,
            max: hint.max === undefined ? undefined : hint.max,
            step: hint.step,
            disabled: disabled,
            "onUpdate:value": function (next) {
              setFieldValue(group, field, next);
            }
          });
        } else if (hint.component === "select" && Array.isArray(hint.options)) {
          control = hc(UI.Select, {
            value: value,
            disabled: disabled,
            options: hint.options.map(function (option) {
              return {
                value: option.value,
                label: option.labelKey ? panel.t(option.labelKey) : asText(option.value)
              };
            }),
            "onUpdate:value": function (next) {
              setFieldValue(group, field, next);
            }
          });
        } else {
          control = hc(UI.Input, {
            value: asText(value),
            disabled: disabled,
            "onUpdate:value": function (next) {
              setFieldValue(group, field, next);
            },
            onBlur: function () {
              setFieldValue(group, field, asText(fieldValue(group, field)));
            }
          });
        }

        return h("div", { class: "sf-field", key: group + "-" + field }, [
          h("label", { class: "sf-field__label" }, label),
          control,
          hint.description ? h("div", { class: "sf-field__hint" }, asText(hint.description)) : null,
          panel.fieldErrors.value && panel.fieldErrors.value[group + "." + field]
            ? h("div", { class: "sf-field__error" }, asText(panel.fieldErrors.value[group + "." + field]))
            : null
        ]);
      }

      function renderConfigCard() {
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
        var disabled = !writable.value;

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
                disabled: disabled || !configured || busy.value === "refresh",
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
                disabled: disabled,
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

      function statusColor(status) {
        if (status === "成功") return "green";
        if (status === "已签到") return "blue";
        return "red";
      }

      function renderSignCard() {
        var rows = results.value.map(function (item, index) {
          return h("div", { class: "sf-result", key: index }, [
            h("span", { class: "sf-result__account" }, asText(item.account)),
            hc(UI.Tag, { color: statusColor(item.status) }, function () {
              return asText(item.status);
            }),
            h("span", { class: "sf-result__message" }, asText(item.message))
          ]);
        });

        return hc(
          UI.Card,
          {
            class: "sf-card",
            title: t("panel.section.sign"),
            extra: writable.value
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

      watch(panel.configRevision, function () {
        snapshotConfig();
      });
      watch(panel.values, function () {
        if (!Object.keys(dirty.value).length) snapshotConfig();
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
