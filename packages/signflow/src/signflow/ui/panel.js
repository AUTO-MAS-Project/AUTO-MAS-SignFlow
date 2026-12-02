/* SignFlow v2 面板：账号、签到、便笺、抽卡与 Token 的统一 Vue 组件。
 * 这里不打包宿主 Vue，只用 globalThis.__AUTO_MAS_HOST__ 提供的运行时；
 * 所有网络请求都走 panel.request，避免插件自己记一套宿主地址。 */
globalThis.__AUTO_MAS_PLUGIN_MODULE__ = (function () {
  const { vue } = globalThis.__AUTO_MAS_HOST__;
  const { computed, defineComponent, h, onMounted, ref } = vue;

  const FALLBACK_FIELDS = [
    { platformId: "skland", field: "SklandToken", labelKey: "panel.platform.skland", actions: [] },
    { platformId: "miyoushe", field: "MiyousheToken", labelKey: "panel.platform.miyoushe", actions: [] },
    { platformId: "cloud_genshin", field: "CloudGenshinToken", labelKey: "panel.platform.cloudGenshin", actions: [] },
    { platformId: "kuro", field: "KuroToken", labelKey: "panel.platform.kuro", actions: [] },
    { platformId: "taygedo", field: "TaygedoToken", labelKey: "panel.platform.taygedo", actions: [] },
  ];
  const GAME_LABELS = {
    genshin: "原神",
    starrail: "崩坏：星穹铁道",
    zzz: "绝区零",
    wuthering: "鸣潮",
    arknights: "明日方舟",
    endfield: "明日方舟：终末地",
  };
  const TAB_ICONS = {
    accounts: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
    sign: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="m8.5 12.5 2.4 2.4 4.8-5.2"/></svg>',
    notes: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h5"/></svg>',
    gacha: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="m12 3 1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="m19 16 .8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/></svg>',
    token: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="7.5" cy="15.5" r="4.5"/><path d="m11 12 9-9M16 4l3 3M18 2l4 4"/></svg>',
  };

  function t(panel, key, fallback) {
    try {
      const value = panel.t(key);
      return value && value !== key ? value : fallback || key;
    } catch (_) {
      return fallback || key;
    }
  }

  function messageOf(error) {
    return error && error.message ? error.message : String(error || "");
  }

  return defineComponent({
    name: "SignFlowPanel",
    props: { panel: { type: Object, required: true } },
    setup(props) {
      const metadata = ref(null);
      const metadataError = ref("");
      const accounts = ref([]);
      const accountsError = ref("");
      const drafts = ref({});
      const lastResult = ref(null);
      const loading = ref(false);
      const signing = ref(false);
      const forceSign = ref(false);
      const activeTab = ref("accounts");
      const newName = ref("");
      const notes = ref(null);
      const notesError = ref("");
      const notesLoading = ref(false);
      const gachaGames = ref([]);
      const gachaGame = ref("arknights");
      const gachaUid = ref("");
      const gachaPool = ref("");
      const gachaAccount = ref("");
      const gachaData = ref(null);
      const gachaError = ref("");
      const gachaLoading = ref(false);
      const tokenRows = ref([]);
      const tokenError = ref("");
      const tokenAccount = ref("");
      const phone = ref("");
      const loginCode = ref("");
      const loginSession = ref("");
      const loginHint = ref("");
      const tokenLoading = ref(false);

      const surface = computed(() => props.panel.surface || props.panel.target?.kind || "settings");
      const isSettings = computed(() => surface.value === "settings");
      const editable = computed(() => isSettings.value && !props.panel.locked.value && !props.panel.busy.value);
      const credentialFields = computed(() => {
        const rows = metadata.value?.credentials;
        return Array.isArray(rows) && rows.length ? rows : FALLBACK_FIELDS;
      });
      const feature = name => metadata.value?.features?.[name] || "unavailable";
      const enabledAccounts = computed(() => accounts.value.filter(account => account.enabled).length);
      const configuredAccounts = computed(() => accounts.value.filter(account => (account.configured || []).length).length);
      const resultSummary = computed(() => {
        const results = lastResult.value?.results || [];
        const ok = results.filter(item => item.status === "成功" || item.status === "已签到" || item.status === "跳过").length;
        return { total: results.length, ok, failed: results.length - ok };
      });
      const lastSignedLabel = computed(() => {
        const finishedAt = lastResult.value?.finishedAt;
        if (!finishedAt) return "—";
        try {
          return new Date(finishedAt).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
        } catch (_) {
          return "—";
        }
      });

      async function api(method, path, body) {
        const result = await props.panel.request(method, path, body);
        const data = result && typeof result === "object" && "data" in result ? result.data : null;
        if (!result || result.ok === false) {
          throw new Error((data && (data.message || data.detail)) || t(props.panel, "panel.errors.request", "请求失败"));
        }
        if (data && data.code && data.code !== 200) {
          throw new Error(data.message || t(props.panel, "panel.errors.request", "请求失败"));
        }
        return data || {};
      }

      function notify(message, bad) {
        if (bad) props.panel.notify("error", message);
        else props.panel.notify("success", message);
      }

      function labelFor(field) {
        const row = credentialFields.value.find(item => item.field === field);
        return row ? t(props.panel, row.labelKey, row.platformId) : field;
      }

      function actionsFor(field) {
        const row = credentialFields.value.find(item => item.field === field);
        return row && Array.isArray(row.actions) ? row.actions : [];
      }

      function ensureDraft(account) {
        const current = drafts.value[account.uid] || {};
        if (!current.tokens) current.tokens = {};
        if (current.name === undefined) current.name = account.name;
        if (current.enabled === undefined) current.enabled = account.enabled;
        if (drafts.value[account.uid] === undefined) drafts.value[account.uid] = current;
        return current;
      }

      function setDraft(account, field, value) {
        ensureDraft(account)[field] = value;
      }

      function setTokenDraft(account, field, value) {
        ensureDraft(account).tokens[field] = value;
      }

      async function loadMetadata() {
        metadataError.value = "";
        try {
          metadata.value = await api("GET", "/metadata");
        } catch (error) {
          metadata.value = null;
          metadataError.value = messageOf(error);
        }
      }

      async function loadAccounts() {
        accountsError.value = "";
        try {
          const data = await api("GET", "/accounts");
          accounts.value = Array.isArray(data.accounts) ? data.accounts : [];
          drafts.value = {};
          for (const account of accounts.value) ensureDraft(account);
        } catch (error) {
          accounts.value = [];
          accountsError.value = messageOf(error);
        }
      }

      async function loadLastResult() {
        try {
          lastResult.value = await api("GET", "/sign/result");
        } catch (_) {
          lastResult.value = null;
        }
      }

      async function loadCore() {
        loading.value = true;
        try {
          await loadMetadata();
          await Promise.allSettled([loadAccounts(), loadLastResult()]);
        } finally {
          loading.value = false;
        }
      }

      async function createAccount() {
        const name = newName.value.trim();
        if (!name) return notify(t(props.panel, "panel.accounts.nameRequired", "先填写账号名称"), true);
        try {
          await api("POST", "/accounts", { name });
          newName.value = "";
          notify(t(props.panel, "panel.accounts.created", "账号已创建"));
          await loadAccounts();
        } catch (error) {
          notify(messageOf(error), true);
        }
      }

      async function saveAccount(account) {
        const draft = ensureDraft(account);
        const tokens = {};
        for (const item of credentialFields.value) {
          const value = String(draft.tokens?.[item.field] || "").trim();
          if (value) tokens[item.field] = value;
        }
        const body = { name: String(draft.name || "").trim(), enabled: Boolean(draft.enabled), tokens };
        const deviceId = String(draft.deviceId || "").trim();
        const deviceFp = String(draft.deviceFp || "").trim();
        if (deviceId) body.deviceId = deviceId;
        if (deviceFp) body.deviceFp = deviceFp;
        try {
          await api("PATCH", `/accounts/${encodeURIComponent(account.uid)}`, body);
          notify(t(props.panel, "panel.accounts.saved", "账号已保存"));
          await loadAccounts();
        } catch (error) {
          notify(messageOf(error), true);
        }
      }

      async function removeAccount(account) {
        const answer = await props.panel.confirm({
          title: t(props.panel, "panel.accounts.deleteTitle", "删除账号"),
          message: t(props.panel, "panel.accounts.deleteConfirm", "删除后该账号的凭据也一并消失，确定吗？"),
          confirmText: t(props.panel, "panel.common.delete", "删除"),
          danger: true,
        });
        if (!answer?.confirmed) return;
        try {
          await api("DELETE", `/accounts/${encodeURIComponent(account.uid)}`);
          notify(t(props.panel, "panel.accounts.deleted", "账号已删除"));
          await loadAccounts();
          if (tokenAccount.value === account.uid) tokenAccount.value = "";
          if (gachaAccount.value === account.uid) gachaAccount.value = "";
        } catch (error) {
          notify(messageOf(error), true);
        }
      }

      async function runSign() {
        signing.value = true;
        try {
          const data = await api("POST", "/sign/run", { force: Boolean(forceSign.value) });
          lastResult.value = {
            finishedAt: new Date().toISOString(),
            results: Array.isArray(data.results) ? data.results : [],
          };
          notify(data.message || t(props.panel, "panel.sign.done", "签到完成"));
          await loadAccounts();
        } catch (error) {
          notify(messageOf(error), true);
        } finally {
          signing.value = false;
        }
      }

      async function queryNotes() {
        notesLoading.value = true;
        notesError.value = "";
        try {
          const data = await api("POST", "/notes/query", {});
          notes.value = Array.isArray(data.data) ? data.data : [];
        } catch (error) {
          notesError.value = messageOf(error);
          notes.value = null;
        } finally {
          notesLoading.value = false;
        }
      }

      async function loadGachaGames() {
        if (feature("gacha") !== "ready") return;
        try {
          const data = await api("GET", "/gacha/games");
          gachaGames.value = Array.isArray(data.games) ? data.games : [];
          if (gachaGames.value.length && !gachaGames.value.includes(gachaGame.value)) {
            gachaGame.value = gachaGames.value[0];
          }
        } catch (error) {
          gachaError.value = messageOf(error);
        }
      }

      async function queryGacha() {
        gachaLoading.value = true;
        gachaError.value = "";
        try {
          gachaData.value = await api("POST", "/gacha/query", {
            game: gachaGame.value,
            playerUid: gachaUid.value.trim(),
            pool: gachaPool.value.trim(),
            page: 1,
            pageSize: 50,
          });
        } catch (error) {
          gachaError.value = messageOf(error);
          gachaData.value = null;
        } finally {
          gachaLoading.value = false;
        }
      }

      async function fetchGacha() {
        if (!gachaAccount.value) return notify(t(props.panel, "panel.gacha.selectAccount", "先选择账号"), true);
        if (!gachaUid.value.trim()) return notify(t(props.panel, "panel.gacha.uidRequired", "先填写游戏 UID"), true);
        gachaLoading.value = true;
        gachaError.value = "";
        try {
          const data = await api("POST", "/gacha/fetch", {
            game: gachaGame.value,
            accountUid: gachaAccount.value,
            playerUid: gachaUid.value.trim(),
            maxPages: 100,
          });
          notify(
            t(props.panel, "panel.gacha.fetchDone", "读取完成：新增 {added} 条，共 {fetched} 条")
              .replace("{added}", String(data.added ?? 0))
              .replace("{fetched}", String(data.fetched ?? 0)),
          );
          await queryGacha();
        } catch (error) {
          gachaError.value = messageOf(error);
        } finally {
          gachaLoading.value = false;
        }
      }

      async function loadTokenStatus() {
        tokenLoading.value = true;
        tokenError.value = "";
        try {
          const data = await api("POST", "/token/status", {});
          tokenRows.value = Array.isArray(data.data) ? data.data : [];
        } catch (error) {
          tokenRows.value = [];
          tokenError.value = messageOf(error);
        } finally {
          tokenLoading.value = false;
        }
      }

      async function refreshToken() {
        if (!tokenAccount.value) return notify(t(props.panel, "panel.token.selectAccount", "先选择账号"), true);
        try {
          const data = await api("POST", "/token/refresh", { accountUid: tokenAccount.value });
          notify(data.message || t(props.panel, "panel.token.refreshed", "刷新完成"));
          await Promise.allSettled([loadTokenStatus(), loadAccounts()]);
        } catch (error) {
          notify(messageOf(error), true);
        }
      }

      async function sendLoginCode() {
        if (!tokenAccount.value) return notify(t(props.panel, "panel.token.selectAccount", "先选择账号"), true);
        if (!/^1\d{10}$/.test(phone.value.trim())) {
          return notify(t(props.panel, "panel.token.phoneInvalid", "手机号格式不对"), true);
        }
        try {
          const opened = await api("POST", "/token/login/open", {
            accountUid: tokenAccount.value,
            phone: phone.value.trim(),
          });
          loginSession.value = opened.sessionId;
          const sent = await api("POST", "/token/login/send", {
            sessionId: opened.sessionId,
            automatic: true,
          });
          loginHint.value = sent.sent
            ? t(props.panel, "panel.token.codeSent", "验证码已发送，请查收短信")
            : sent.message || t(props.panel, "panel.token.codeSendFailed", "验证码未发出，请检查云码密钥或改用自动验证");
          notify(loginHint.value);
        } catch (error) {
          notify(messageOf(error), true);
        }
      }

      async function submitLoginCode() {
        if (!loginSession.value) return notify(t(props.panel, "panel.token.sendFirst", "先发送验证码"), true);
        try {
          await api("POST", "/token/login/submit", {
            sessionId: loginSession.value,
            code: loginCode.value.trim(),
          });
          loginSession.value = "";
          loginCode.value = "";
          loginHint.value = "";
          notify(t(props.panel, "panel.token.loginDone", "登录成功，凭据已写回账号"));
          await Promise.allSettled([loadTokenStatus(), loadAccounts()]);
        } catch (error) {
          notify(messageOf(error), true);
        }
      }

      function statusTag(status) {
        if (status === "跳过") {
          return h("span", { class: ["sf-tag", "sf-skip"] }, status);
        }
        const ok = status === "成功" || status === "已签到";
        return h("span", { class: ["sf-tag", ok ? "sf-ok" : "sf-bad"] }, status || t(props.panel, "panel.result.failed", "失败"));
      }

      function renderResultTable() {
        const results = lastResult.value?.results || [];
        if (!results.length) return h("div", { class: "sf-empty" }, t(props.panel, "panel.result.empty", "暂无签到结果"));
        return h("div", { class: "sf-table-wrap" }, [
          h("table", { class: "sf-table" }, [
            h("thead", {}, [
              h("tr", {}, ["platform", "account", "game", "status", "reward", "reason"].map(key =>
                h("th", { key }, t(props.panel, `panel.result.${key}`, key))
              )),
            ]),
            h("tbody", {}, results.map((item, index) =>
              h("tr", { key: index }, [
                h("td", {}, item.platform || "-"),
                h("td", {}, item.account || "-"),
                h("td", {}, item.game || "-"),
                h("td", {}, statusTag(item.status)),
                h("td", {}, item.reward || "-"),
                h("td", { class: "sf-muted" }, ((item.details || []).map(detail => detail.reason).filter(Boolean).join("；")) || item.reason || ""),
              ])
            )),
          ]),
        ]);
      }

      function renderAccount(account) {
        const draft = ensureDraft(account);
        const configured = Array.isArray(account.configured) ? account.configured : [];
        const initials = String(account.name || "S").trim().slice(0, 1).toUpperCase();
        return h("article", { class: "sf-account-card", key: account.uid }, [
          h("div", { class: "sf-account-head" }, [
            h("div", { class: "sf-account-avatar" }, initials),
            h("div", { class: "sf-account-identity" }, [
              h("input", {
                class: "sf-input sf-name",
                value: draft.name ?? account.name,
                disabled: !editable.value,
                onInput: event => setDraft(account, "name", event.target.value),
              }),
              h("div", { class: "sf-account-meta" }, [
                h("span", {}, `${t(props.panel, "panel.accounts.lastSigned", "最近签到")} ${account.lastSignedOn || t(props.panel, "panel.accounts.never", "从未")}`),
                h("span", { class: "sf-meta-dot" }),
                h("span", { class: "sf-mono" }, `UID ${account.uid}`),
              ]),
            ]),
            h("label", { class: "sf-switch" }, [
              h("input", {
                type: "checkbox",
                checked: Boolean(draft.enabled),
                disabled: !editable.value,
                onChange: event => setDraft(account, "enabled", event.target.checked),
              }),
              h("span", { class: "sf-switch-track" }),
              h("span", { class: "sf-switch-label" }, t(props.panel, "panel.accounts.enabled", "启用")),
            ]),
            editable.value ? h("div", { class: "sf-account-actions" }, [
              h("button", { class: "sf-btn sf-btn-ghost", onClick: () => saveAccount(account) }, t(props.panel, "panel.common.save", "保存")),
              h("button", { class: "sf-btn sf-btn-danger-ghost", onClick: () => removeAccount(account) }, t(props.panel, "panel.common.delete", "删除")),
            ]) : null,
          ]),
          h("div", { class: "sf-account-badges" }, credentialFields.value.map(item =>
            h("span", { class: ["sf-tag", configured.includes(item.field) ? "sf-ok" : "sf-tag-muted"], key: item.field }, [
              h("span", { class: "sf-dot" }),
              labelFor(item.field),
            ])
          )),
          editable.value ? h("details", { class: "sf-credentials" }, [
            h("summary", {}, [
              h("span", {}, t(props.panel, "panel.accounts.credentials", "凭据与设备")),
              h("span", { class: "sf-summary-count" }, `${configured.length}/${credentialFields.value.length}`),
            ]),
            h("div", { class: "sf-grid" }, credentialFields.value.map(item => {
              const actions = actionsFor(item.field);
              return h("label", { class: "sf-field", key: item.field }, [
                h("span", { class: "sf-field-label" }, [
                  labelFor(item.field),
                  actions.length ? h("span", { class: "sf-muted sf-small" }, ` · ${actions.join(" / ")}`) : null,
                ]),
                h("input", {
                  class: "sf-input",
                  type: "password",
                  placeholder: configured.includes(item.field)
                    ? t(props.panel, "panel.accounts.keepBlank", "已配置，留空不修改")
                    : t(props.panel, "panel.accounts.tokenPlaceholder", "粘贴凭据"),
                  onInput: event => setTokenDraft(account, item.field, event.target.value),
                }),
              ]);
            }).concat([
              h("label", { class: "sf-field", key: "device-id" }, [
                h("span", {}, t(props.panel, "panel.accounts.deviceId", "米游社设备 ID")),
                h("input", { class: "sf-input", placeholder: t(props.panel, "panel.accounts.keepBlankShort", "留空不修改"), onInput: event => setDraft(account, "deviceId", event.target.value) }),
              ]),
              h("label", { class: "sf-field", key: "device-fp" }, [
                h("span", {}, t(props.panel, "panel.accounts.deviceFp", "米游社设备指纹")),
                h("input", { class: "sf-input", placeholder: t(props.panel, "panel.accounts.keepBlankShort", "留空不修改"), onInput: event => setDraft(account, "deviceFp", event.target.value) }),
              ]),
            ])),
          ]) : null,
        ]);
      }

      function renderSettingsCard() {
        return h("section", { class: "sf-card sf-settings-card" }, [
          h("div", { class: "sf-section-head" }, [
            h("div", {}, [
              h("span", { class: "sf-eyebrow" }, "SIGN SCHEDULE"),
              h("h3", { class: "sf-card-title" }, t(props.panel, "panel.config.title", "签到设置")),
            ]),
            h("span", { class: "sf-pill" }, t(props.panel, "panel.config.badge", "自动运行")),
          ]),
          h(globalThis.__AUTO_MAS_HOST__.blocks.DeclarativeGroup, { panel: props.panel, groups: ["Sign", "Cache"] }),
        ]);
      }

      function renderOverviewCard() {
        return h("section", { class: "sf-card sf-overview-card" }, [
          h("div", { class: "sf-section-head" }, [
            h("div", {}, [
              h("span", { class: "sf-eyebrow" }, "AT A GLANCE"),
              h("h3", { class: "sf-card-title" }, t(props.panel, "panel.overview.title", "运行概览")),
            ]),
          ]),
          h("div", { class: "sf-stat-grid" }, [
            h("div", { class: "sf-stat" }, [h("strong", {}, String(accounts.value.length)), h("span", {}, t(props.panel, "panel.overview.accounts", "社区账号"))]),
            h("div", { class: "sf-stat" }, [h("strong", {}, String(enabledAccounts.value)), h("span", {}, t(props.panel, "panel.overview.enabled", "已启用"))]),
            h("div", { class: "sf-stat" }, [h("strong", {}, String(configuredAccounts.value)), h("span", {}, t(props.panel, "panel.overview.configured", "已有凭据"))]),
            h("div", { class: "sf-stat" }, [h("strong", {}, lastSignedLabel.value), h("span", {}, t(props.panel, "panel.overview.last", "最近签到"))]),
          ]),
          h("div", { class: "sf-overview-foot" }, [
            h("span", { class: ["sf-status-dot", feature("notes") === "ready" ? "sf-status-on" : ""] }),
            h("span", {}, `便笺 ${feature("notes") === "ready" ? t(props.panel, "panel.common.ready", "已就绪") : t(props.panel, "panel.common.off", "未启用")}`),
            h("span", { class: "sf-overview-sep" }),
            h("span", { class: ["sf-status-dot", feature("gacha") === "ready" ? "sf-status-on" : ""] }),
            h("span", {}, `抽卡 ${feature("gacha") === "ready" ? t(props.panel, "panel.common.ready", "已就绪") : t(props.panel, "panel.common.off", "未启用")}`),
          ]),
          h("div", { class: "sf-coach sf-coach-tip" }, [
            h("span", { class: "sf-coach-icon" }, "i"),
            h("div", {}, [
              h("strong", {}, t(props.panel, "panel.coin.title", "米游币每日任务")),
              h("p", {}, t(props.panel, "panel.coin.hint", "开启「签到米游币」后，米游社签到会顺带完成讨论区签到、阅读、点赞与分享任务；失败只作为可选结果展示，不影响游戏签到完成判定。")),
            ]),
          ]),
        ]);
      }

      function renderAccountsTab() {
        return h("div", { class: "sf-stack" }, [
          isSettings.value ? h("div", { class: "sf-settings-layout" }, [renderSettingsCard(), renderOverviewCard()]) : null,
          h("section", { class: "sf-card sf-accounts-card" }, [
            h("div", { class: "sf-section-head sf-accounts-head" }, [
              h("div", {}, [
                h("span", { class: "sf-eyebrow" }, "COMMUNITY ACCOUNTS"),
                h("h3", { class: "sf-card-title" }, t(props.panel, "panel.accounts.title", "社区账号")),
                h("p", { class: "sf-section-desc" }, t(props.panel, "panel.accounts.desc", "每个账号独立保存社区凭据与签到状态。")),
              ]),
              editable.value ? h("div", { class: "sf-create-row" }, [
                h("input", {
                  class: "sf-input sf-new-name",
                  value: newName.value,
                  placeholder: t(props.panel, "panel.accounts.newPlaceholder", "新账号名称"),
                  onInput: event => { newName.value = event.target.value; },
                }),
                h("button", { class: "sf-btn sf-primary", onClick: createAccount }, t(props.panel, "panel.accounts.create", "新建账号")),
              ]) : null,
            ]),
            accountsError.value ? h("div", { class: "sf-alert" }, accountsError.value) : null,
            accounts.value.length ? h("div", { class: "sf-account-list" }, accounts.value.map(renderAccount)) : h("div", { class: "sf-empty sf-empty-card" }, t(props.panel, "panel.accounts.empty", "还没有账号，先新建一个。")),
          ]),
          h("section", { class: "sf-card sf-sign-card" }, [
            h("div", { class: "sf-section-head" }, [
              h("div", {}, [
                h("span", { class: "sf-eyebrow" }, "SIGN RUN"),
                h("h3", { class: "sf-card-title" }, t(props.panel, "panel.sign.title", "立即签到")),
              ]),
              h("div", { class: "sf-sign-actions" }, [
                editable.value ? h("label", { class: "sf-check" }, [
                  h("input", { type: "checkbox", checked: forceSign.value, onChange: event => { forceSign.value = event.target.checked; } }),
                  h("span", {}, t(props.panel, "panel.sign.force", "强制重签")),
                ]) : null,
                editable.value ? h("button", { class: "sf-btn sf-primary", disabled: signing.value, onClick: runSign }, signing.value ? t(props.panel, "panel.sign.running", "签到中…") : t(props.panel, "panel.sign.run", "开始签到")) : null,
              ]),
            ]),
            h("div", { class: "sf-result-summary" }, [
              h("span", { class: "sf-summary-chip" }, `${t(props.panel, "panel.sign.total", "结果")} ${resultSummary.value.total}`),
              h("span", { class: "sf-summary-chip sf-summary-ok" }, `${t(props.panel, "panel.sign.ok", "成功")} ${resultSummary.value.ok}`),
              h("span", { class: "sf-summary-chip sf-summary-bad" }, `${t(props.panel, "panel.sign.failed", "失败")} ${resultSummary.value.failed}`),
            ]),
            renderResultTable(),
          ]),
        ]);
      }

      function renderNotesTab() {
        if (feature("notes") !== "ready") {
          return h("div", { class: "sf-empty" }, t(props.panel, "panel.notes.unavailable", "日常便笺插件未启用"));
        }
        return h("div", { class: "sf-stack" }, [
          h("div", { class: "sf-row" }, [
            h("div", { class: "sf-card-title" }, t(props.panel, "panel.notes.title", "日常便笺")),
            h("span", { class: "sf-grow" }),
            h("button", { class: "sf-btn", disabled: notesLoading.value, onClick: queryNotes }, notesLoading.value ? t(props.panel, "panel.common.loading", "加载中…") : t(props.panel, "panel.notes.query", "查询便笺")),
          ]),
          notesError.value ? h("div", { class: "sf-alert" }, notesError.value) : null,
          notes.value === null ? h("div", { class: "sf-empty" }, t(props.panel, "panel.notes.hint", "点击查询读取当前账号的日常便笺。")) :
            notes.value.length === 0 ? h("div", { class: "sf-empty" }, t(props.panel, "panel.notes.empty", "没有查询到便笺。")) :
            notes.value.map((note, index) => h("div", { class: "sf-card", key: index }, [
              h("div", { class: "sf-card-title" }, `${note.game || note.gameName || t(props.panel, "panel.notes.title", "日常便笺")} ${note.account || note.name || ""}`),
              h("div", { class: "sf-tags" }, (note.tasks || []).map((task, taskIndex) => h("span", {
                class: ["sf-tag", task.status === "完成" || task.done ? "sf-ok" : ""],
                key: taskIndex,
              }, `${task.name || task.title || "任务"} ${task.status || task.progress || ""}`))),
              h("div", { class: "sf-tags" }, (note.resources || []).map((resource, resourceIndex) => h("span", {
                class: "sf-tag sf-warn",
                key: resourceIndex,
              }, `${resource.name || ""}：${resource.value ?? ""}`))),
            ])),
        ]);
      }

      function renderGachaTab() {
        if (feature("gacha") !== "ready") {
          return h("div", { class: "sf-empty" }, t(props.panel, "panel.gacha.unavailable", "抽卡记录插件未启用"));
        }
        return h("div", { class: "sf-stack" }, [
          h("div", { class: "sf-row sf-wrap" }, [
            h("div", { class: "sf-card-title" }, t(props.panel, "panel.gacha.title", "抽卡记录")),
            h("select", { class: "sf-input sf-select", value: gachaGame.value, onChange: event => { gachaGame.value = event.target.value; } },
              gachaGames.value.map(game => h("option", { value: game, key: game }, GAME_LABELS[game] || game))),
            h("input", { class: "sf-input", value: gachaUid.value, placeholder: t(props.panel, "panel.gacha.playerUid", "游戏 UID"), onInput: event => { gachaUid.value = event.target.value; } }),
            h("input", { class: "sf-input", value: gachaPool.value, placeholder: t(props.panel, "panel.gacha.pool", "卡池（可留空）"), onInput: event => { gachaPool.value = event.target.value; } }),
            h("button", { class: "sf-btn", disabled: gachaLoading.value, onClick: queryGacha }, t(props.panel, "panel.gacha.query", "查询")),
          ]),
          h("div", { class: "sf-row sf-wrap" }, [
            h("select", { class: "sf-input sf-select", value: gachaAccount.value, onChange: event => { gachaAccount.value = event.target.value; } }, [
              h("option", { value: "" }, t(props.panel, "panel.gacha.selectAccount", "选择账号")),
              ...accounts.value.map(account => h("option", { value: account.uid, key: account.uid }, account.name)),
            ]),
            h("button", { class: "sf-btn", disabled: gachaLoading.value, onClick: fetchGacha }, t(props.panel, "panel.gacha.fetch", "从账号读取记录")),
          ]),
          gachaError.value ? h("div", { class: "sf-alert" }, gachaError.value) : null,
          gachaData.value ? h("div", { class: "sf-card" }, [
            h("div", { class: "sf-muted" }, t(props.panel, "panel.gacha.summary", "共 {total} 条 · 角色 {players} 个 · 卡池 {pools} 个")
              .replace("{total}", String(gachaData.value.total ?? 0))
              .replace("{players}", String((gachaData.value.players || []).length))
              .replace("{pools}", String((gachaData.value.pools || []).length))),
            h("div", { class: "sf-tags" }, (gachaData.value.pools || []).map((pool, index) =>
              h("span", { class: "sf-tag", key: index }, `${pool.name || pool.pool || ""} · ${pool.total ?? 0} 条 · 距上次六星 ${pool.pity ?? "-"}`))),
            h("div", { class: "sf-table-wrap" }, [
              h("table", { class: "sf-table" }, [
                h("thead", {}, [h("tr", {}, ["time", "poolName", "rarity", "name"].map(key => h("th", { key }, t(props.panel, `panel.gacha.${key}`, key))))]),
                h("tbody", {}, (gachaData.value.data || []).map((record, index) => h("tr", { key: index }, [
                  h("td", { class: "sf-muted" }, record.time || record.gachaTs || ""),
                  h("td", {}, record.pool || record.poolName || ""),
                  h("td", {}, record.rarity ?? ""),
                  h("td", {}, record.name || record.charName || ""),
                ]))),
              ]),
            ]),
          ]) : null,
        ]);
      }

      function renderTokenTab() {
        if (feature("token") !== "ready") {
          return h("div", { class: "sf-empty" }, t(props.panel, "panel.token.unavailable", "Token 插件未启用"));
        }
        return h("div", { class: "sf-stack" }, [
          h("div", { class: "sf-row sf-wrap" }, [
            h("div", { class: "sf-card-title" }, t(props.panel, "panel.token.title", "凭据维护")),
            h("button", { class: "sf-btn", disabled: tokenLoading.value, onClick: loadTokenStatus }, t(props.panel, "panel.token.status", "盘点状态")),
            h("select", { class: "sf-input sf-select", value: tokenAccount.value, onChange: event => { tokenAccount.value = event.target.value; } }, [
              h("option", { value: "" }, t(props.panel, "panel.token.selectAccount", "选择账号")),
              ...accounts.value.map(account => h("option", { value: account.uid, key: account.uid }, account.name)),
            ]),
            h("button", { class: "sf-btn", onClick: refreshToken }, t(props.panel, "panel.token.refresh", "刷新凭据")),
          ]),
          tokenError.value ? h("div", { class: "sf-alert" }, tokenError.value) : null,
          tokenRows.value.length ? h("div", { class: "sf-table-wrap" }, [
            h("table", { class: "sf-table" }, [
              h("thead", {}, [h("tr", {}, [t(props.panel, "panel.token.account", "账号"), t(props.panel, "panel.token.fields", "凭据")])]),
              h("tbody", {}, tokenRows.value.map((row, index) => h("tr", { key: index }, [
                h("td", {}, row.name || row.account || row.uid || ""),
                h("td", {}, (row.fields || row.items || []).map(field => {
                  const name = field.field || field.name || field;
                  const ok = field.configured ?? field.valid ?? true;
                  return h("span", { class: ["sf-tag", ok ? "sf-ok" : "sf-bad"], key: name }, labelFor(name));
                })),
              ]))),
            ]),
          ]) : h("div", { class: "sf-empty" }, t(props.panel, "panel.token.empty", "暂无凭据状态，点击盘点。")),
          h("div", { class: "sf-card" }, [
            h("div", { class: "sf-card-title" }, t(props.panel, "panel.token.loginTitle", "库街区短信登录")),
            h("div", { class: "sf-row sf-wrap" }, [
              h("input", { class: "sf-input", value: phone.value, placeholder: t(props.panel, "panel.token.phone", "手机号"), onInput: event => { phone.value = event.target.value; } }),
              h("button", { class: "sf-btn", onClick: sendLoginCode }, t(props.panel, "panel.token.sendCode", "发送验证码")),
              h("input", { class: "sf-input", value: loginCode.value, placeholder: t(props.panel, "panel.token.code", "短信验证码"), onInput: event => { loginCode.value = event.target.value; } }),
              h("button", { class: "sf-btn", onClick: submitLoginCode }, t(props.panel, "panel.token.submit", "提交登录")),
            ]),
            loginHint.value ? h("div", { class: "sf-muted" }, loginHint.value) : null,
          ]),
        ]);
      }

      function renderTools() {
        return h("div", { class: "sf-stack" }, [
          h("div", { class: "sf-card" }, [
            h("div", { class: "sf-card-title" }, t(props.panel, "panel.tools.title", "社区概况")),
            h("div", { class: "sf-muted" }, t(props.panel, "panel.tools.readonly", "工具页只读；账号编辑和签到设置请到插件设置页完成。")),
            h("div", { class: "sf-tags" }, [
              h("span", { class: "sf-tag sf-ok" }, `${t(props.panel, "panel.tools.accounts", "账号")}：${accounts.value.length}`),
              h("span", { class: "sf-tag" }, `${t(props.panel, "panel.tools.last", "最近结果")}：${(lastResult.value?.results || []).length}`),
              ...["notes", "gacha", "token"].map(name => h("span", {
                class: ["sf-tag", feature(name) === "ready" ? "sf-ok" : "sf-bad"],
                key: name,
              }, `${name}: ${feature(name)}`)),
            ]),
          ]),
          h("div", { class: "sf-card" }, [
            h("div", { class: "sf-card-title" }, t(props.panel, "panel.result.title", "最近签到结果")),
            renderResultTable(),
          ]),
        ]);
      }

      function renderTabButton(id, label) {
        return h("button", {
          class: ["sf-tab", activeTab.value === id ? "sf-tab-on" : ""],
          onClick: () => { activeTab.value = id; },
        }, [
          h("span", { class: "sf-tab-icon", innerHTML: TAB_ICONS[id] || "" }),
          h("span", {}, label),
          id === "accounts" && accounts.value.length ? h("span", { class: "sf-tab-count" }, String(accounts.value.length)) : null,
        ]);
      }

      function renderContent() {
        if (!isSettings.value) return renderTools();
        if (activeTab.value === "sign") return h("div", { class: "sf-stack" }, [
          h("section", { class: "sf-card sf-sign-card" }, [
            h("div", { class: "sf-section-head" }, [
              h("div", {}, [
                h("span", { class: "sf-eyebrow" }, "SIGN RUN"),
                h("h3", { class: "sf-card-title" }, t(props.panel, "panel.sign.title", "立即签到")),
              ]),
              h("div", { class: "sf-sign-actions" }, [
                editable.value ? h("label", { class: "sf-check" }, [
                  h("input", { type: "checkbox", checked: forceSign.value, onChange: event => { forceSign.value = event.target.checked; } }),
                  h("span", {}, t(props.panel, "panel.sign.force", "强制重签")),
                ]) : null,
                editable.value ? h("button", { class: "sf-btn sf-primary", disabled: signing.value, onClick: runSign }, signing.value ? t(props.panel, "panel.sign.running", "签到中…") : t(props.panel, "panel.sign.run", "开始签到")) : null,
              ]),
            ]),
            h("div", { class: "sf-result-summary" }, [
              h("span", { class: "sf-summary-chip" }, `${t(props.panel, "panel.sign.total", "结果")} ${resultSummary.value.total}`),
              h("span", { class: "sf-summary-chip sf-summary-ok" }, `${t(props.panel, "panel.sign.ok", "成功")} ${resultSummary.value.ok}`),
              h("span", { class: "sf-summary-chip sf-summary-bad" }, `${t(props.panel, "panel.sign.failed", "失败")} ${resultSummary.value.failed}`),
            ]),
            renderResultTable(),
          ]),
        ]);
        if (activeTab.value === "notes") return renderNotesTab();
        if (activeTab.value === "gacha") return renderGachaTab();
        if (activeTab.value === "token") return renderTokenTab();
        return renderAccountsTab();
      }

      onMounted(async () => {
        await loadCore();
        if (feature("gacha") === "ready") await loadGachaGames();
        if (feature("token") === "ready") await loadTokenStatus();
      });

      return () => {
        const tabs = [
          ["accounts", "panel.tabs.accounts", "账号与设置"],
          ["sign", "panel.tabs.sign", "签到结果"],
          ["notes", "panel.tabs.notes", "便笺"],
          ["gacha", "panel.tabs.gacha", "抽卡"],
          ["token", "panel.tabs.token", "Token"],
        ];
        return h("div", { class: "signflow-panel" }, [
          h("header", { class: "sf-hero" }, [
            h("div", { class: "sf-hero-main" }, [
              h("div", { class: "sf-logo" }, [h("span", {}, "S")]),
              h("div", { class: "sf-hero-copy" }, [
                h("span", { class: "sf-eyebrow" }, "SIGNFLOW · COMMUNITY"),
                h("h2", { class: "sf-title" }, t(props.panel, "panel.title", "SignFlow 游戏社区")),
                h("p", { class: "sf-subtitle" }, t(props.panel, "panel.subtitle", "账号、签到、便笺、抽卡与凭据维护统一在这里完成。")),
              ]),
            ]),
            h("div", { class: "sf-hero-stats" }, [
              h("div", { class: "sf-hero-stat" }, [h("strong", {}, String(accounts.value.length)), h("span", {}, t(props.panel, "panel.overview.accounts", "社区账号"))]),
              h("div", { class: "sf-hero-stat" }, [h("strong", {}, String(enabledAccounts.value)), h("span", {}, t(props.panel, "panel.overview.enabled", "已启用"))]),
              h("div", { class: "sf-hero-stat" }, [h("strong", {}, lastSignedLabel.value), h("span", {}, t(props.panel, "panel.overview.last", "最近签到"))]),
            ]),
          ]),
          metadataError.value ? h("div", { class: "sf-alert" }, [
            h("span", {}, `${t(props.panel, "panel.metadata.failed", "能力清单读取失败")}：${metadataError.value}`),
            h("button", { class: "sf-btn", onClick: loadMetadata }, t(props.panel, "panel.common.retry", "重试")),
          ]) : null,
          !editable.value && isSettings.value ? h("div", { class: "sf-muted" }, t(props.panel, "panel.locked", "当前页面只读。")) : null,
          isSettings.value ? h("nav", { class: "sf-tabs" }, tabs.map(([id, key, fallback]) => renderTabButton(id, t(props.panel, key, fallback)))) : null,
          h("main", { class: "sf-content" }, renderContent()),
        ]);
      };
    },
  });
})();
