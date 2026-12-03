/* SignFlow v2 面板：账号、签到、便笺、抽卡与 Token 的统一 Vue 组件。
 * 这里不打包宿主 Vue，只用 globalThis.__AUTO_MAS_HOST__ 提供的运行时；
 * 所有网络请求都走 panel.request，避免插件自己记一套宿主地址。 */
globalThis.__AUTO_MAS_PLUGIN_MODULE__ = (function () {
  const { vue } = globalThis.__AUTO_MAS_HOST__;
  const { computed, defineComponent, h, onMounted, onUnmounted, ref, watch } = vue;
  const QRCode = globalThis.__AUTO_MAS_HOST__.antd?.QRCode || null;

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
    notes: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h5"/></svg>',
    gacha: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="m12 3 1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="m19 16 .8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/></svg>',
    token: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="7.5" cy="15.5" r="4.5"/><path d="m11 12 9-9M16 4l3 3M18 2l4 4"/></svg>',
  };
  const LOGIN_ICONS = {
    qr: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM18 18h3v3h-3z"/></svg>',
    eye: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><circle cx="12" cy="12" r="3"/></svg>',
    eyeOff: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><circle cx="12" cy="12" r="3"/><path d="m3 3 18 18"/></svg>',
  };

  function t(panel, key, fallback) {
    try {
      const value = panel.t(key);
      if (value && value !== key) return value;
      return fallback === undefined ? key : fallback;
    } catch (_) {
      return fallback === undefined ? key : fallback;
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
      const managedUid = ref("");
      const managedDraft = ref(null);
      const manageSaving = ref(false);
      const togglingUid = ref("");
const togglingValue = ref(null);
      const revealedTokens = ref({});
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

      const manageLogin = ref(null);
      const qrTicket = ref("");
      const qrDevice = ref("");
      const qrUrl = ref("");
      const qrStatus = ref("idle");
      const qrStatusText = ref("");
      const qrLoading = ref(false);
      const qrSaving = ref(false);
      const passwordPhone = ref("");
      const passwordValue = ref("");
      const passwordLoading = ref(false);
      const smsPhone = ref("");
      const smsCode = ref("");
      const smsSession = ref("");
      const smsSessionUid = ref("");
      const smsSessionPhone = ref("");
      const smsSending = ref(false);
      const smsSubmitting = ref(false);
      const smsNotice = ref("");
      const loginError = ref("");
      let qrTimer = null;
      let qrSession = 0;
      let qrPolling = false;
      let smsEpoch = 0;

      const surface = computed(() => props.panel.surface || props.panel.target?.kind || "settings");
      const isSettings = computed(() => surface.value === "settings");
      const editable = computed(() => isSettings.value && !props.panel.locked.value && !props.panel.busy.value);
      const credentialFields = computed(() => {
        const rows = metadata.value?.credentials;
        return Array.isArray(rows) && rows.length ? rows : FALLBACK_FIELDS;
      });
      const feature = name => metadata.value?.features?.[name] || "unavailable";
      const managedAccount = computed(() => accounts.value.find(account => account.uid === managedUid.value) || null);
      const managedConfiguredCount = computed(() => {
        const account = managedAccount.value;
        const draft = managedDraft.value;
        if (!account || !draft) return 0;
        const configured = new Set(account.configured || []);
        for (const item of credentialFields.value) {
          if (String(draft.tokens?.[item.field] || "").trim()) configured.add(item.field);
        }
        return configured.size;
      });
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
          return new Date(finishedAt).toLocaleTimeString(localeOf(), { hour: "2-digit", minute: "2-digit" });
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

      const PHONE_PATTERN = /^1[3-9]\d{9}$/;

      function isPhone(value) {
        return PHONE_PATTERN.test(String(value || "").trim());
      }

      function localeOf() {
        try {
          return props.panel.locale.value || undefined;
        } catch (_) {
          return undefined;
        }
      }

      function gameLabel(key) {
        return t(props.panel, `panel.game.${key}`, GAME_LABELS[key] || key);
      }

      /* ---------- 插件配置：完全由宿主的 ComponentHint 驱动 ---------- */

      const cfgValues = ref({});
      const cfgBase = ref({});
      const cfgDirty = ref({});
      const cfgSaving = ref(false);

      function cfgGroupLabel(group) {
        return t(props.panel, `${group}.label`, group);
      }

      function cfgLabel(group, field) {
        return t(props.panel, `${group}.${field}.label`, field);
      }

      function cfgDescription(group, field, hint) {
        if (hint && hint.description) return hint.description;
        return t(props.panel, `${group}.${field}.description`, "");
      }

      function cfgError(group, field) {
        const errors = props.panel.fieldErrors && props.panel.fieldErrors.value;
        return (errors && errors[`${group}.${field}`]) || "";
      }

      function sameConfigValue(left, right) {
        const normalize = value => (value === null || value === undefined ? "" : value);
        return normalize(left) === normalize(right);
      }

      function hostConfigSnapshot() {
        const groups = props.panel.groups && props.panel.groups.value ? props.panel.groups.value : [];
        const values = props.panel.values && props.panel.values.value ? props.panel.values.value : {};
        const next = {};
        for (const group of groups) {
          const name = group && group.name ? group.name : "";
          if (!name) continue;
          const source = values[name] && typeof values[name] === "object" ? values[name] : {};
          const bucket = {};
          for (const hint of group.hints || []) {
            if (!hint || !hint.field) continue;
            bucket[hint.field] = source[hint.field];
          }
          next[name] = bucket;
        }
        return next;
      }

      function refreshConfig() {
        // 宿主每次重载配置或切换语言都会推进 configRevision：重设基线，
        // 但已经改动、且仍与宿主不同的草稿要留着，不能被静默吞掉。
        const host = hostConfigSnapshot();
        const merged = {};
        for (const [name, bucket] of Object.entries(host)) merged[name] = { ...bucket };
        const kept = {};
        for (const [key, entry] of Object.entries(cfgDirty.value)) {
          const bucket = merged[entry.group];
          if (!bucket || !(entry.field in bucket)) continue;
          if (sameConfigValue(bucket[entry.field], entry.value)) continue;
          bucket[entry.field] = entry.value;
          kept[key] = entry;
        }
        cfgBase.value = host;
        cfgValues.value = merged;
        cfgDirty.value = kept;
      }

      function cfgValue(group, field) {
        const bucket = cfgValues.value[group];
        return bucket ? bucket[field] : undefined;
      }

      function setConfigField(group, field, value) {
        cfgValues.value = {
          ...cfgValues.value,
          [group]: { ...(cfgValues.value[group] || {}), [field]: value },
        };
        const base = cfgBase.value[group] ? cfgBase.value[group][field] : undefined;
        const dirty = { ...cfgDirty.value };
        const key = `${group}.${field}`;
        // 改回原值不算改动，避免保存按钮永久亮着、也避免无意义提交。
        if (sameConfigValue(base, value)) delete dirty[key];
        else dirty[key] = { group, field, value };
        cfgDirty.value = dirty;
      }

      const cfgDirtyCount = computed(() => Object.keys(cfgDirty.value).length);

      function resetConfig() {
        refreshConfig();
        cfgDirty.value = {};
      }

      async function saveConfig() {
        const changes = Object.values(cfgDirty.value).map(entry => ({
          group: entry.group,
          field: entry.field,
          value: entry.value,
        }));
        if (!changes.length) return;
        cfgSaving.value = true;
        try {
          const result = await props.panel.saveConfig(changes);
          if (result && result.ok === false) {
            const code = result.code || "unknown";
            notify(
              `${t(props.panel, "panel.config.saveFailed", "设置保存失败")}：${t(props.panel, `panel.config.code.${code}`, code)}`,
              true,
            );
            return;
          }
          // 宿主回读完成前先用本次提交值当基线，界面不会先闪回旧值。
          const next = {};
          for (const [name, bucket] of Object.entries(cfgValues.value)) next[name] = { ...bucket };
          cfgBase.value = next;
          cfgDirty.value = {};
          notify(t(props.panel, "panel.config.saved", "设置已保存"));
        } catch (error) {
          notify(messageOf(error), true);
        } finally {
          cfgSaving.value = false;
        }
      }

      function optionLabel(group, field, option) {
        if (option && option.label) return option.label;
        const value = option ? option.value : "";
        return t(props.panel, `${group}.${field}.option.${value}`, String(value));
      }

      function cfgSwitchControl(group, hint, disabled) {
        const value = Boolean(cfgValue(group, hint.field));
        return h("label", { class: "sf-switch" }, [
          h("input", {
            type: "checkbox",
            checked: value,
            disabled,
            onChange: event => setConfigField(group, hint.field, event.target.checked),
          }),
          h("span", { class: "sf-switch-track" }),
          h("span", { class: "sf-switch-label" }, value
            ? t(props.panel, "panel.config.on", "开")
            : t(props.panel, "panel.config.off", "关")),
        ]);
      }

      function cfgTextControl(group, hint, disabled, type) {
        const field = hint.field;
        return h("input", {
          class: "sf-input",
          type: type || "text",
          value: cfgValue(group, field) ?? "",
          placeholder: hint.format || undefined,
          disabled,
          onInput: event => setConfigField(group, field, event.target.value),
        });
      }

      function cfgNumberControl(group, hint, disabled) {
        const field = hint.field;
        const current = cfgValue(group, field);
        return h("input", {
          class: "sf-input",
          type: "number",
          value: current === null || current === undefined ? "" : String(current),
          min: hint.min === null || hint.min === undefined ? undefined : String(hint.min),
          max: hint.max === null || hint.max === undefined ? undefined : String(hint.max),
          step: hint.step === null || hint.step === undefined ? "any" : String(hint.step),
          disabled,
          onInput: event => {
            const text = String(event.target.value || "").trim();
            if (!text) return setConfigField(group, field, null);
            const value = Number(text);
            setConfigField(group, field, Number.isFinite(value) ? value : null);
          },
          onBlur: () => {
            // 失焦时按 min/max 夹一次，免得把越界值提交给宿主校验。
            const current2 = cfgValue(group, field);
            if (typeof current2 !== "number") return;
            let next = current2;
            if (typeof hint.min === "number" && next < hint.min) next = hint.min;
            if (typeof hint.max === "number" && next > hint.max) next = hint.max;
            if (next !== current2) setConfigField(group, field, next);
          },
        });
      }

      function cfgSelectControl(group, hint, disabled) {
        const field = hint.field;
        const current = cfgValue(group, field);
        const options = Array.isArray(hint.options) ? hint.options : [];
        return h("select", {
          class: "sf-input sf-select",
          disabled,
          onChange: event => {
            const picked = options.find(option => String(option.value) === event.target.value);
            setConfigField(group, field, picked ? picked.value : event.target.value);
          },
        }, [
          current === null || current === undefined
            ? h("option", { value: "", disabled: true, selected: true }, t(props.panel, "panel.config.selectPlaceholder", "请选择"))
            : null,
          ...options.map(option => h("option", {
            value: String(option.value),
            selected: String(option.value) === String(current),
          }, optionLabel(group, field, option))),
        ]);
      }

      function cfgSegmentedControl(group, hint, disabled) {
        const field = hint.field;
        const current = cfgValue(group, field);
        const options = Array.isArray(hint.options) ? hint.options : [];
        return h("div", { class: "sf-tags" }, options.map(option => h("button", {
          class: ["sf-tag", String(option.value) === String(current) ? "sf-primary" : ""],
          type: "button",
          key: String(option.value),
          disabled,
          onClick: () => setConfigField(group, field, option.value),
        }, optionLabel(group, field, option))));
      }

      function cfgPathControl(group, hint, disabled) {
        const field = hint.field;
        const pick = async () => {
          if (disabled) return;
          try {
            const picked = await props.panel.pickPath({
              mode: hint.path_kind === "directory" ? "folder" : "file",
              defaultPath: cfgValue(group, field) || "",
            });
            if (picked) setConfigField(group, field, picked);
          } catch (error) {
            notify(messageOf(error), true);
          }
        };
        return h("div", { class: "sf-row" }, [
          h("input", {
            class: "sf-input sf-grow",
            type: "text",
            value: cfgValue(group, field) ?? "",
            readOnly: true,
            disabled,
          }),
          h("button", {
            class: "sf-btn sf-btn-ghost",
            type: "button",
            disabled,
            onClick: pick,
          }, t(props.panel, "panel.config.pickPath", "选择")),
        ]);
      }

      function cfgButtonControl(group, hint, disabled) {
        const busy = hint.state === "busy";
        return h("button", {
          class: "sf-btn",
          type: "button",
          disabled: disabled || busy,
          onClick: async () => {
            try {
              const status = await props.panel.runAction(group, hint.field);
              if (status === "error") {
                notify(`${cfgLabel(group, hint.field)} ${t(props.panel, "panel.config.actionFailed", "执行失败")}`, true);
              }
            } catch (error) {
              notify(messageOf(error), true);
            }
          },
        }, busy ? t(props.panel, "panel.common.loading", "加载中…") : cfgLabel(group, hint.field));
      }

      function configControl(group, hint, disabled) {
        if (hint.masked) {
          // 掩码字段宿主不允许经 saveConfig 写回，这里只提示，不假装可改。
          return h("input", {
            class: "sf-input",
            type: "password",
            value: "",
            disabled: true,
            placeholder: t(props.panel, "panel.config.masked", "已设置；如需更换请到账号管理里更新凭据"),
          });
        }
        const component = hint.component || "input";
        const widget = hint.widget || "";
        if (component === "switch") return cfgSwitchControl(group, hint, disabled);
        if (component === "button" || component === "dropdown-button") return cfgButtonControl(group, hint, disabled);
        if (component === "path") return cfgPathControl(group, hint, disabled);
        if (component === "number") return cfgNumberControl(group, hint, disabled);
        if (component === "select" || component === "ref-select") return cfgSelectControl(group, hint, disabled);
        if (component === "segmented" || widget === "segmented") return cfgSegmentedControl(group, hint, disabled);
        if (component === "time" || hint.format === "time") return cfgTextControl(group, hint, disabled, "time");
        if (component === "date") return cfgTextControl(group, hint, disabled, "date");
        if (component === "datetime" || hint.format === "datetime") return cfgTextControl(group, hint, disabled, "datetime-local");
        if (hint.secret) return cfgTextControl(group, hint, disabled, "password");
        if (component === "textarea" || widget === "textarea") {
          return h("textarea", {
            class: "sf-input",
            value: cfgValue(group, hint.field) ?? "",
            disabled,
            rows: 3,
            onInput: event => setConfigField(group, hint.field, event.target.value),
          });
        }
        return cfgTextControl(group, hint, disabled);
      }

      function renderConfigField(group, hint, disabled) {
        const errors = cfgError(group, hint.field);
        const description = cfgDescription(group, hint.field, hint);
        return h("div", { class: "sf-field sf-config-field", key: hint.field }, [
          h("div", { class: "sf-field-head" }, [
            h("span", { class: "sf-field-label" }, cfgLabel(group, hint.field)),
            description ? h("span", { class: "sf-small sf-muted" }, description) : null,
          ]),
          configControl(group, hint, disabled || hint.editable === false),
          errors ? h("span", { class: "sf-warn sf-small" }, errors) : null,
        ]);
      }

      function renderConfigCard() {
        const groups = props.panel.groups && props.panel.groups.value ? props.panel.groups.value : [];
        const disabled = !editable.value;
        const body = [];
        for (const group of groups) {
          const hints = (group.hints || []).filter(hint => hint && hint.field);
          if (!hints.length) continue;
          body.push(h("div", { class: "sf-config-group", key: group.name }, [
            h("div", { class: "sf-row sf-config-head" }, [
              h("strong", {}, cfgGroupLabel(group.name)),
            ]),
            ...hints.map(hint => renderConfigField(group.name, hint, disabled)),
          ]));
        }
        if (!body.length) return null;
        return h("section", { class: "sf-card sf-config-card" }, [
          h("div", { class: "sf-section-head" }, [
            h("div", {}, [
              h("span", { class: "sf-eyebrow" }, t(props.panel, "panel.config.eyebrow", "PLUGIN CONFIG")),
              h("h3", { class: "sf-card-title" }, t(props.panel, "panel.config.title", "签到设置")),
            ]),
            h("div", { class: "sf-row sf-config-actions" }, [
              cfgDirtyCount.value
                ? h("span", { class: "sf-pill" }, t(props.panel, "panel.config.dirty", "{count} 项未保存").replace("{count}", String(cfgDirtyCount.value)))
                : null,
              h("button", {
                class: "sf-btn sf-btn-ghost",
                type: "button",
                disabled: !cfgDirtyCount.value || cfgSaving.value,
                onClick: resetConfig,
              }, t(props.panel, "panel.config.reset", "还原")),
              h("button", {
                class: "sf-btn",
                type: "button",
                disabled: disabled || !cfgDirtyCount.value || cfgSaving.value,
                onClick: saveConfig,
              }, cfgSaving.value ? t(props.panel, "panel.common.saving", "保存中…") : t(props.panel, "panel.common.save", "保存")),
            ]),
          ]),
          ...body,
        ]);
      }

      function labelFor(field) {
        const row = credentialFields.value.find(item => item.field === field);
        return row ? t(props.panel, row.labelKey, row.platformId) : field;
      }

      function actionsFor(field) {
        const row = credentialFields.value.find(item => item.field === field);
        return row && Array.isArray(row.actions) ? row.actions : [];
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

      function prioritizeEnabledAccounts(items) {
        return [...items].sort(
          (left, right) => Number(Boolean(right.enabled)) - Number(Boolean(left.enabled)),
        );
      }

      function prioritizeConfiguredFields(items, configuredFields) {
        const configured = new Set(configuredFields);
        return [...items].sort(
          (left, right) => Number(configured.has(right.field)) - Number(configured.has(left.field)),
        );
      }

      async function loadAccounts() {
        accountsError.value = "";
        try {
          const data = await api("GET", "/accounts");
          accounts.value = prioritizeEnabledAccounts(
            Array.isArray(data.accounts) ? data.accounts : [],
          );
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

      const managedDirty = computed(() => {
        const account = managedAccount.value;
        const draft = managedDraft.value;
        if (!account || !draft) return false;
        if (String(draft.name || "").trim() !== String(account.name || "").trim()) return true;
        if (Boolean(draft.enabled) !== Boolean(account.enabled)) return true;
        if (String(draft.deviceId || "").trim() || String(draft.deviceFp || "").trim()) return true;
        return Object.keys(draft.tokens || {}).some(field => String(draft.tokens[field] || "").trim() !== "");
      });

      async function requestCloseManage() {
        if (manageSaving.value) return;
        if (!managedDirty.value) {
          closeManage(true);
          return;
        }
        let answer = null;
        try {
          answer = await props.panel.confirm({
            title: t(props.panel, "panel.accounts.discardTitle", "放弃未保存的改动？"),
            message: t(props.panel, "panel.accounts.discardConfirm", "关闭后本次填写的内容不会保存。"),
            confirmText: t(props.panel, "panel.common.discard", "放弃修改"),
            danger: true,
          });
        } catch (error) {
          notify(messageOf(error), true);
          return;
        }
        if (answer && answer.confirmed) closeManage(true);
      }

      function openManage(account) {
        if (!editable.value) return;
        managedUid.value = account.uid;
        managedDraft.value = {
          name: account.name || "",
          enabled: Boolean(account.enabled),
          tokens: {},
          deviceId: "",
          deviceFp: "",
        };
      }

      function closeManage(force = false) {
        if (manageSaving.value && !force) return;
        resetCredentialLogin();
        managedUid.value = "";
        managedDraft.value = null;
      }

      function updateManagedField(field, value) {
        if (!managedDraft.value) return;
        managedDraft.value = { ...managedDraft.value, [field]: value };
      }

      function updateManagedToken(field, value) {
        if (!managedDraft.value) return;
        managedDraft.value = {
          ...managedDraft.value,
          tokens: { ...managedDraft.value.tokens, [field]: value },
        };
      }

      async function saveManagedAccount() {
        const account = managedAccount.value;
        const draft = managedDraft.value;
        if (!account || !draft) return;
        const name = String(draft.name || "").trim();
        if (!name) return notify(t(props.panel, "panel.accounts.nameRequired", "先填写账号名称"), true);

        const tokens = {};
        for (const item of credentialFields.value) {
          const value = String(draft.tokens?.[item.field] || "").trim();
          if (value) tokens[item.field] = value;
        }
        const body = { name, enabled: Boolean(draft.enabled), tokens };
        const deviceId = String(draft.deviceId || "").trim();
        const deviceFp = String(draft.deviceFp || "").trim();
        if (deviceId) body.deviceId = deviceId;
        if (deviceFp) body.deviceFp = deviceFp;

        manageSaving.value = true;
        try {
          await api("PATCH", `/accounts/${encodeURIComponent(account.uid)}`, body);
          notify(t(props.panel, "panel.accounts.saved", "账号已保存"));
          closeManage(true);
          await loadAccounts();
        } catch (error) {
          notify(messageOf(error), true);
        } finally {
          manageSaving.value = false;
        }
      }

      async function toggleAccount(account, enabled) {
        if (!editable.value || togglingUid.value) return;
        togglingUid.value = account.uid;
        togglingValue.value = Boolean(enabled);
        try {
          await api("PATCH", `/accounts/${encodeURIComponent(account.uid)}`, { enabled });
          await loadAccounts();
        } catch (error) {
          notify(messageOf(error), true);
          await loadAccounts();
        } finally {
          togglingUid.value = "";
          togglingValue.value = null;
        }
      }

      function credentialLoginKind(field) {
        if (field === "SklandToken" || field === "MiyousheToken") return "qr";
        if (field === "TaygedoToken") return "password";
        if (field === "KuroToken") return "sms";
        return "";
      }

      function credentialLoginLabel(field) {
        const kind = credentialLoginKind(field);
        if (kind === "qr") return t(props.panel, "panel.accounts.qrLogin", "扫码获取 Token");
        if (kind === "password") return t(props.panel, "panel.accounts.passwordLogin", "账密获取 Token");
        if (kind === "sms") return t(props.panel, "panel.accounts.smsLogin", "短信获取 Token");
        return t(props.panel, "panel.accounts.manualCredential", "手动粘贴凭据");
      }

      function orderedCredentialFields() {
        const order = ["SklandToken", "MiyousheToken", "CloudGenshinToken", "TaygedoToken", "KuroToken"];
        return [...credentialFields.value].sort((left, right) => {
          const leftIndex = order.indexOf(left.field);
          const rightIndex = order.indexOf(right.field);
          return (leftIndex === -1 ? 99 : leftIndex) - (rightIndex === -1 ? 99 : rightIndex);
        });
      }

      function resetCredentialLogin() {
        if (qrTimer) {
          clearTimeout(qrTimer);
          qrTimer = null;
        }
        qrSession += 1;
        qrPolling = false;
        qrTicket.value = "";
        qrDevice.value = "";
        qrUrl.value = "";
        qrStatus.value = "idle";
        qrStatusText.value = "";
        qrLoading.value = false;
        qrSaving.value = false;
        passwordPhone.value = "";
        passwordValue.value = "";
        passwordLoading.value = false;
        smsPhone.value = "";
        smsCode.value = "";
        smsSession.value = "";
        smsSessionUid.value = "";
        smsSessionPhone.value = "";
        smsSending.value = false;
        smsSubmitting.value = false;
        smsNotice.value = "";
        loginError.value = "";
        smsEpoch += 1;
        revealedTokens.value = {};
        manageLogin.value = null;
      }

      function openCredentialLogin(field) {
        if (!editable.value || manageSaving.value) return;
        const kind = credentialLoginKind(field);
        if (!kind) return;
        if (kind === "qr") {
          void startQrLogin(field);
          return;
        }
        resetCredentialLogin();
        manageLogin.value = { kind, field };
      }

      function toggleTokenVisibility(field) {
        revealedTokens.value = {
          ...revealedTokens.value,
          [field]: !revealedTokens.value[field],
        };
      }

      function scheduleQrPoll(session) {
        if (qrTimer) clearTimeout(qrTimer);
        qrTimer = setTimeout(() => {
          qrTimer = null;
          void pollQrLogin(session);
        }, 2000);
      }

      async function startQrLogin(field) {
        const provider = field === "SklandToken" ? "skland" : "miyoushe";
        resetCredentialLogin();
        const session = qrSession;
        manageLogin.value = { kind: "qr", field, provider };
        qrStatus.value = "loading";
        qrStatusText.value = t(props.panel, "panel.accounts.qrGenerating", "正在生成二维码…");
        qrLoading.value = true;
        try {
          const data = await api("POST", "/token/qr/create", { provider });
          if (session !== qrSession) return;
          qrTicket.value = String(data.ticket || "");
          qrDevice.value = String(data.device || "");
          qrUrl.value = String(data.qr_url || "");
          if (!qrTicket.value || !qrUrl.value) {
            throw new Error(t(props.panel, "panel.accounts.qrCreateMissing", "二维码服务没有返回完整信息"));
          }
          qrStatus.value = "waiting";
          qrStatusText.value = t(props.panel, "panel.accounts.qrWaiting", "请使用对应社区 App 扫码");
          scheduleQrPoll(session);
        } catch (error) {
          if (session !== qrSession) return;
          qrStatus.value = "error";
          qrStatusText.value = messageOf(error) || t(props.panel, "panel.accounts.qrFailed", "二维码获取失败");
        } finally {
          if (session === qrSession) qrLoading.value = false;
        }
      }

      async function pollQrLogin(session) {
        if (session !== qrSession || !manageLogin.value || !qrTicket.value) return;
        if (qrPolling) {
          scheduleQrPoll(session);
          return;
        }
        qrPolling = true;
        try {
          const data = await api("POST", "/token/qr/check", {
            provider: manageLogin.value.provider,
            ticket: qrTicket.value,
            device: qrDevice.value,
          });
          if (session !== qrSession || !manageLogin.value) return;
          const status = String(data.status || "");
          if (status === "Init") {
            qrStatus.value = "waiting";
            qrStatusText.value = t(props.panel, "panel.accounts.qrWaiting", "请使用对应社区 App 扫码");
            scheduleQrPoll(session);
            return;
          }
          if (status === "Scanned") {
            qrStatus.value = "scanned";
            qrStatusText.value = t(props.panel, "panel.accounts.qrScanned", "已扫码，请在手机上确认");
            scheduleQrPoll(session);
            return;
          }
          if (status === "Confirmed") {
            await completeQrLogin(session, data);
            return;
          }
          qrUrl.value = "";
          qrStatus.value = status === "Expired" ? "expired" : "error";
          qrStatusText.value = data.message || (status === "Canceled"
            ? t(props.panel, "panel.accounts.qrCanceled", "扫码登录已取消")
            : status === "Expired"
              ? t(props.panel, "panel.accounts.qrExpired", "二维码已失效，请重新获取")
              : t(props.panel, "panel.accounts.qrFailed", "二维码获取失败"));
        } catch (error) {
          if (session !== qrSession) return;
          qrStatusText.value = messageOf(error) || t(props.panel, "panel.accounts.qrRetrying", "网络波动，正在重试…");
          scheduleQrPoll(session);
        } finally {
          if (session === qrSession) qrPolling = false;
        }
      }

      async function completeQrLogin(session, data) {
        const login = manageLogin.value;
        if (!login || session !== qrSession) return;
        const credential = login.provider === "skland"
          ? String(data.scan_code || "")
          : String(data.cookies_str || "");
        if (!credential) {
          qrStatus.value = "error";
          qrStatusText.value = t(props.panel, "panel.accounts.qrNoCredential", "扫码成功，但没有拿到可用凭据，请重新获取");
          return;
        }
        qrStatus.value = "saving";
        qrStatusText.value = t(props.panel, "panel.accounts.qrSaving", "正在保存凭据…");
        qrSaving.value = true;
        try {
          const saved = await api("POST", "/token/qr/save", {
            accountUid: managedUid.value,
            provider: login.provider,
            credential,
          });
          if (session !== qrSession) return;
          updateManagedToken(login.field, "");
          await loadAccounts();
          qrStatus.value = "done";
          qrStatusText.value = saved.message || t(props.panel, "panel.accounts.loginSuccess", "Token 已获取并保存");
          notify(qrStatusText.value);
          setTimeout(() => {
            if (session === qrSession) resetCredentialLogin();
          }, 900);
        } catch (error) {
          if (session !== qrSession) return;
          qrStatus.value = "error";
          qrStatusText.value = messageOf(error) || t(props.panel, "panel.accounts.loginFailed", "获取 Token 失败");
        } finally {
          if (session === qrSession) qrSaving.value = false;
        }
      }

      function retryQrLogin() {
        const field = manageLogin.value?.field;
        if (field) void startQrLogin(field);
      }

      async function submitPasswordLogin() {
        const account = managedAccount.value;
        if (!account) return;
        const phone = passwordPhone.value.trim();
        const password = passwordValue.value;
        if (!phone || !password) {
          loginError.value = t(props.panel, "panel.accounts.passwordRequired", "请填写账号和密码");
          return;
        }
        passwordLoading.value = true;
        loginError.value = "";
        try {
          const saved = await api("POST", "/token/password/login", {
            accountUid: account.uid,
            phone,
            password,
          });
          updateManagedToken("TaygedoToken", "");
          await loadAccounts();
          notify(saved.message || t(props.panel, "panel.accounts.loginSuccess", "Token 已获取并保存"));
          resetCredentialLogin();
        } catch (error) {
          loginError.value = messageOf(error) || t(props.panel, "panel.accounts.loginFailed", "获取 Token 失败");
        } finally {
          passwordLoading.value = false;
        }
      }

      function updateSmsPhone(value) {
        smsPhone.value = value;
        if (smsSessionPhone.value && value.trim() !== smsSessionPhone.value) {
          smsEpoch += 1;
          smsSession.value = "";
          smsSessionUid.value = "";
          smsSessionPhone.value = "";
          smsCode.value = "";
          smsNotice.value = "";
          smsSending.value = false;
          smsSubmitting.value = false;
        }
      }

      function isCurrentSmsRequest(epoch, accountUid, phone) {
        return epoch === smsEpoch
          && managedUid.value === accountUid
          && manageLogin.value?.kind === "sms"
          && smsPhone.value.trim() === phone;
      }

      async function sendSmsLoginCode() {
        const account = managedAccount.value;
        if (!account || smsSending.value) return;
        const accountUid = account.uid;
        const phone = smsPhone.value.trim();
        if (!isPhone(phone)) {
          loginError.value = t(props.panel, "panel.accounts.phoneInvalid", "手机号格式不对");
          return;
        }
        const epoch = ++smsEpoch;
        smsSending.value = true;
        loginError.value = "";
        smsNotice.value = "";
        try {
          let sessionId = smsSession.value;
          if (sessionId && smsSessionUid.value !== accountUid) {
            sessionId = "";
            smsSession.value = "";
            smsSessionUid.value = "";
            smsSessionPhone.value = "";
          }
          if (!sessionId) {
            const opened = await api("POST", "/token/login/open", {
              accountUid,
              phone,
            });
            if (!isCurrentSmsRequest(epoch, accountUid, phone)) return;
            sessionId = String(opened.sessionId || "");
            if (!sessionId) throw new Error(t(props.panel, "panel.accounts.smsOpenFailed", "未能开启短信登录"));
            smsSession.value = sessionId;
            smsSessionUid.value = accountUid;
            smsSessionPhone.value = phone;
          }
          const sent = await api("POST", "/token/login/send", {
            sessionId,
            automatic: true,
          });
          if (!isCurrentSmsRequest(epoch, accountUid, phone)) return;
          smsNotice.value = sent.sent
            ? (sent.message || t(props.panel, "panel.accounts.smsSent", "验证码已发送，请查收短信"))
            : (sent.message || t(props.panel, "panel.accounts.smsNotSent", "验证码未发出，请检查云码配置或改用其它方式"));
          if (sent.sent) notify(smsNotice.value);
        } catch (error) {
          if (!isCurrentSmsRequest(epoch, accountUid, phone)) return;
          loginError.value = messageOf(error) || t(props.panel, "panel.accounts.smsSendFailed", "验证码发送失败");
        } finally {
          if (epoch === smsEpoch) smsSending.value = false;
        }
      }

      async function submitSmsLogin() {
        if (smsSubmitting.value) return;
        const account = managedAccount.value;
        if (!account) return;
        const epoch = smsEpoch;
        const sessionId = smsSession.value;
        const code = smsCode.value.trim();
        if (!sessionId) {
          loginError.value = t(props.panel, "panel.accounts.smsSendFirst", "先发送验证码");
          return;
        }
        if (!/^\d{6}$/.test(code)) {
          loginError.value = t(props.panel, "panel.accounts.smsCodeInvalid", "请输入六位短信验证码");
          return;
        }
        if (
          smsSessionUid.value !== account.uid
          || smsSessionPhone.value !== smsPhone.value.trim()
        ) {
          loginError.value = t(
            props.panel,
            "panel.accounts.smsSessionStale",
            "验证码会话已失效，请重新发送",
          );
          return;
        }
        smsSubmitting.value = true;
        loginError.value = "";
        try {
          const saved = await api("POST", "/token/login/submit", {
            sessionId,
            code,
            accountUid: account.uid,
          });
          if (epoch !== smsEpoch || managedUid.value !== account.uid) return;
          updateManagedToken("KuroToken", "");
          await loadAccounts();
          notify(saved.message || t(props.panel, "panel.accounts.loginSuccess", "Token 已获取并保存"));
          resetCredentialLogin();
        } catch (error) {
          if (epoch !== smsEpoch || managedUid.value !== account.uid) return;
          loginError.value = messageOf(error) || t(props.panel, "panel.accounts.loginFailed", "获取 Token 失败");
        } finally {
          if (epoch === smsEpoch) smsSubmitting.value = false;
        }
      }

      async function removeAccount(account) {
        let answer = null;
        try {
          answer = await props.panel.confirm({
            title: t(props.panel, "panel.accounts.deleteTitle", "删除账号"),
            message: t(props.panel, "panel.accounts.deleteConfirm", "删除后该账号的凭据也一并消失，确定吗？"),
            confirmText: t(props.panel, "panel.common.delete", "删除"),
            danger: true,
          });
        } catch (error) {
          notify(messageOf(error), true);
          return;
        }
        if (!answer || !answer.confirmed) return;
        manageSaving.value = true;
        try {
          await api("DELETE", `/accounts/${encodeURIComponent(account.uid)}`);
          notify(t(props.panel, "panel.accounts.deleted", "账号已删除"));
          if (managedUid.value === account.uid) closeManage(true);
          await loadAccounts();
          if (tokenAccount.value === account.uid) tokenAccount.value = "";
          if (gachaAccount.value === account.uid) gachaAccount.value = "";
        } catch (error) {
          notify(messageOf(error), true);
        } finally {
          manageSaving.value = false;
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
        if (!isPhone(phone.value)) {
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
            accountUid: tokenAccount.value,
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

      function renderForceCheck() {
        const hint = t(
          props.panel,
          "panel.sign.forceHint",
          "勾选后会忽略本地“今天已签到”的记录，重新执行一轮签到；已签到的平台仍会返回“已签到”，不会重复领取奖励。",
        );
        return h("label", { class: "sf-check sf-check-tip", "data-tooltip": hint }, [
          h("input", { type: "checkbox", checked: forceSign.value, onChange: event => { forceSign.value = event.target.checked; } }),
          h("span", {}, t(props.panel, "panel.sign.force", "强制重签")),
          h("span", { class: "sf-info", "aria-hidden": "true" }, "?"),
        ]);
      }

      function resultReason(item) {
        return ((item.details || []).map(detail => detail.reason).filter(Boolean).join("；")) || item.reason || "";
      }

      function formatResultTime(value) {
        if (!value) return "";
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return String(value);
        return date.toLocaleString(localeOf(), { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
      }

      function renderResults() {
        const results = lastResult.value?.results || [];
        if (!results.length) return h("div", { class: "sf-empty" }, t(props.panel, "panel.result.empty", "暂无签到结果"));
        const groups = new Map();
        for (const item of results) {
          const key = item.platform || t(props.panel, "panel.result.ungrouped", "未分组");
          if (!groups.has(key)) groups.set(key, []);
          groups.get(key).push(item);
        }
        const finishedAt = formatResultTime(lastResult.value?.finishedAt);
        return h("div", { class: "sf-result-list" }, [...groups.entries()].map(([platform, items], groupIndex) => {
          const failed = items.filter(item => !["成功", "已签到", "跳过"].includes(item.status)).length;
          const hasSkip = items.some(item => item.status === "跳过");
          const summaryLabel = failed
            ? t(props.panel, "panel.result.groupFailed", "{count} 项失败").replace("{count}", String(failed))
            : hasSkip
              ? t(props.panel, "panel.result.groupDone", "全部完成")
              : t(props.panel, "panel.result.groupOk", "全部成功");
          return h("article", { class: "sf-result-card", key: `${platform}-${groupIndex}` }, [
            h("div", { class: "sf-result-head" }, [
              h("div", { class: "sf-result-title" }, [
                h("strong", { class: "sf-result-game" }, platform),
                h("span", { class: "sf-result-platform" }, `${items.length} ${t(props.panel, "panel.result.count", "条签到结果")}`),
              ]),
              h("span", { class: ["sf-tag", failed ? "sf-bad" : "sf-ok"] }, summaryLabel),
            ]),
            h("div", { class: "sf-result-rows" }, items.map((item, index) => {
              const ok = item.status === "成功" || item.status === "已签到";
              const skipped = item.status === "跳过";
              const reason = resultReason(item);
              return h("div", { class: "sf-result-row", key: index }, [
                h("span", { class: ["sf-result-check", ok ? "sf-check-ok" : skipped ? "sf-check-skip" : "sf-check-bad"] }, ok ? "✓" : skipped ? "–" : "!"),
                h("div", { class: "sf-result-main" }, [
                  h("div", { class: "sf-result-row-head" }, [
                    h("strong", { class: "sf-result-row-title" }, item.game || "-"),
                    statusTag(item.status),
                  ]),
                  h("div", { class: "sf-result-sub" }, item.account || "-"),
                  h("div", { class: "sf-result-meta-line" }, [
                    item.reward ? h("span", { class: "sf-result-reward" }, `${t(props.panel, "panel.result.reward", "奖励")} ${item.reward}`) : null,
                    finishedAt ? h("span", { class: "sf-result-time" }, `${t(props.panel, "panel.result.executedAt", "执行于")} ${finishedAt}`) : null,
                  ]),
                  reason ? h("div", { class: "sf-result-reason" }, reason) : null,
                ]),
              ]);
            })),
          ]);
        }));
      }

      function renderAccount(account) {
        const configured = Array.isArray(account.configured) ? account.configured : [];
        const initials = String(account.name || "S").trim().slice(0, 1).toUpperCase();
        const credentialSummary = t(props.panel, "panel.accounts.credentialSummary", "{configured}/{total} 项凭据")
          .replace("{configured}", String(configured.length))
          .replace("{total}", String(credentialFields.value.length));
        return h("article", { class: "sf-account-card", key: account.uid }, [
          h("div", { class: "sf-account-head" }, [
            h("div", { class: "sf-account-avatar" }, initials),
            h("div", { class: "sf-account-identity" }, [
              h("div", { class: "sf-account-name-line" }, [
                h("span", { class: "sf-account-name" }, account.name || t(props.panel, "panel.accounts.unnamed", "未命名账号")),
                account.enabled ? null : h("span", { class: "sf-tag sf-tag-muted" }, t(props.panel, "panel.accounts.disabled", "已停用")),
              ]),
              h("div", { class: "sf-account-meta" }, [
                h("span", {}, `${t(props.panel, "panel.accounts.lastSigned", "最近签到")} ${account.lastSignedOn || t(props.panel, "panel.accounts.never", "从未")}`),
                h("span", { class: "sf-meta-dot" }),
                h("span", {}, credentialSummary),
              ]),
            ]),
            h("label", { class: "sf-switch" }, [
              h("input", {
                type: "checkbox",
                checked: togglingUid.value === account.uid && togglingValue.value !== null
                  ? togglingValue.value
                  : Boolean(account.enabled),
                disabled: !editable.value || togglingUid.value === account.uid,
                onChange: event => toggleAccount(account, event.target.checked),
              }),
              h("span", { class: "sf-switch-track" }),
              h("span", { class: "sf-switch-label" }, t(props.panel, "panel.accounts.enabled", "启用")),
            ]),
            editable.value ? h("div", { class: "sf-account-actions" }, [
              h("button", { class: "sf-btn sf-btn-ghost", onClick: () => openManage(account) }, t(props.panel, "panel.accounts.manage", "管理账号")),
            ]) : null,
          ]),
          h("div", { class: "sf-account-badges" }, prioritizeConfiguredFields(credentialFields.value, configured).map(item =>
            h("span", { class: ["sf-tag", configured.includes(item.field) ? "sf-ok" : "sf-tag-muted"], key: item.field }, [
              h("span", { class: "sf-dot" }),
              labelFor(item.field),
            ])
          )),
        ]);
      }

      function renderManageDrawer() {
        const account = managedAccount.value;
        const draft = managedDraft.value;
        if (!account || !draft) return null;
        const configured = new Set(account.configured || []);
        const total = credentialFields.value.length;
        const countText = t(props.panel, "panel.accounts.configuredCount", "{count}/{total} 已配置")
          .replace("{count}", String(managedConfiguredCount.value))
          .replace("{total}", String(total));
        return h("div", { class: "sf-drawer-mask", onClick: () => requestCloseManage() }, [
          h("aside", {
            class: "sf-drawer",
            role: "dialog",
            "aria-modal": "true",
            "aria-label": t(props.panel, "panel.accounts.manage", "管理账号"),
            onClick: event => event.stopPropagation(),
          }, [
            h("header", { class: "sf-drawer-head" }, [
              h("div", {}, [
                h("span", { class: "sf-eyebrow" }, t(props.panel, "panel.eyebrow.account", "账号")),
                h("h3", { class: "sf-drawer-title" }, t(props.panel, "panel.accounts.manage", "管理账号")),
                h("p", { class: "sf-drawer-sub" }, account.name || t(props.panel, "panel.accounts.unnamed", "未命名账号")),
              ]),
              h("button", {
                class: "sf-drawer-close",
                type: "button",
                "aria-label": t(props.panel, "panel.common.cancel", "取消"),
                onClick: () => requestCloseManage(),
              }, "×"),
            ]),
            h("div", { class: "sf-drawer-body" }, [
              h("label", { class: "sf-field" }, [
                h("span", { class: "sf-field-label" }, t(props.panel, "panel.accounts.accountName", "账号名称")),
                h("input", {
                  class: "sf-input",
                  value: draft.name,
                  maxlength: 40,
                  disabled: manageSaving.value,
                  onInput: event => updateManagedField("name", event.target.value),
                }),
              ]),
              h("section", { class: "sf-drawer-section" }, [
                h("div", { class: "sf-drawer-section-head" }, [
                  h("strong", {}, t(props.panel, "panel.accounts.credentialsSection", "平台凭据")),
                  h("span", { class: "sf-muted sf-small" }, countText),
                ]),
                ...orderedCredentialFields().map(item => {
                  const loginKind = credentialLoginKind(item.field);
                  return h("div", { class: "sf-field", key: item.field }, [
                    h("div", { class: "sf-field-head" }, [
                      h("span", { class: "sf-field-label" }, labelFor(item.field)),
                      loginKind
                        ? h("button", {
                            class: "sf-login-link",
                            type: "button",
                            disabled: manageSaving.value,
                            onClick: () => openCredentialLogin(item.field),
                          }, [
                            loginKind === "qr" ? h("span", { class: "sf-login-icon", innerHTML: LOGIN_ICONS.qr }) : null,
                            credentialLoginLabel(item.field),
                          ])
                        : h("span", { class: "sf-login-manual" }, credentialLoginLabel(item.field)),
                    ]),
                    h("div", { class: "sf-token-input-wrap" }, [
                      h("input", {
                        class: "sf-input",
                        type: revealedTokens.value[item.field] ? "text" : "password",
                        value: draft.tokens?.[item.field] || "",
                        placeholder: configured.has(item.field)
                          ? t(props.panel, "panel.accounts.keepBlank", "已配置，留空不修改")
                          : t(props.panel, "panel.accounts.tokenPlaceholder", "粘贴凭据"),
                        disabled: manageSaving.value,
                        onInput: event => updateManagedToken(item.field, event.target.value),
                      }),
                      h("button", {
                        class: "sf-token-eye",
                        type: "button",
                        title: revealedTokens.value[item.field]
                          ? t(props.panel, "panel.accounts.hideCredential", "隐藏凭据")
                          : t(props.panel, "panel.accounts.showCredential", "显示凭据"),
                        disabled: manageSaving.value,
                        innerHTML: revealedTokens.value[item.field] ? LOGIN_ICONS.eyeOff : LOGIN_ICONS.eye,
                        onClick: () => toggleTokenVisibility(item.field),
                      }),
                    ]),
                  ]);
                }),
              ]),
              h("section", { class: "sf-drawer-section" }, [
                h("div", { class: "sf-drawer-section-head" }, [
                  h("strong", {}, t(props.panel, "panel.accounts.deviceSection", "设备信息")),
                  h("span", { class: "sf-muted sf-small" }, t(props.panel, "panel.accounts.deviceHint", "选填，留空不修改")),
                ]),
                h("label", { class: "sf-field" }, [
                  h("span", { class: "sf-field-label" }, t(props.panel, "panel.accounts.deviceId", "米游社设备 ID")),
                  h("input", {
                    class: "sf-input",
                    value: draft.deviceId,
                    disabled: manageSaving.value,
                    onInput: event => updateManagedField("deviceId", event.target.value),
                  }),
                ]),
                h("label", { class: "sf-field" }, [
                  h("span", { class: "sf-field-label" }, t(props.panel, "panel.accounts.deviceFp", "米游社设备指纹")),
                  h("input", {
                    class: "sf-input",
                    value: draft.deviceFp,
                    disabled: manageSaving.value,
                    onInput: event => updateManagedField("deviceFp", event.target.value),
                  }),
                ]),
              ]),
              h("div", { class: "sf-drawer-note" }, [
                h("span", { class: "sf-drawer-note-icon" }, "!"),
                h("div", {}, [
                  h("strong", { class: "sf-drawer-note-title" }, t(props.panel, "panel.accounts.disclaimerTitle", "账密获取 Token 免责声明")),
                  h("p", {}, t(props.panel, "panel.accounts.disclaimerBody", "账号密码与登录凭据仅保存在本机，用于向对应游戏社区发起签到与便笺查询，不会上传到任何第三方服务。账密登录属于社区非官方渠道，可能出现凭据失效或触发风控，请自行评估后使用。")),
                ]),
              ]),
            ]),
            h("footer", { class: "sf-drawer-foot" }, [
              h("button", {
                class: "sf-btn sf-btn-danger-ghost",
                type: "button",
                disabled: manageSaving.value,
                onClick: () => removeAccount(account),
              }, t(props.panel, "panel.common.delete", "删除")),
              h("div", { class: "sf-drawer-foot-actions" }, [
                h("button", { class: "sf-btn", type: "button", disabled: manageSaving.value, onClick: () => requestCloseManage() }, t(props.panel, "panel.common.cancel", "取消")),
                h("button", { class: "sf-btn sf-primary", type: "button", disabled: manageSaving.value, onClick: saveManagedAccount },
                  manageSaving.value ? t(props.panel, "panel.common.saving", "保存中…") : t(props.panel, "panel.common.save", "保存")),
              ]),
            ]),
          ]),
        ]);
      }

      function renderQrLogin() {
        const status = qrStatus.value;
        const showQr = qrUrl.value && status !== "error" && status !== "expired";
        return h("div", { class: "sf-qr-login" }, [
          h("div", { class: "sf-qr-frame" }, [
            showQr
              ? (QRCode
                  ? h(QRCode, { value: qrUrl.value, size: 220, bordered: false })
                  : h("div", { class: "sf-qr-fallback" }, qrUrl.value))
              : h("div", { class: "sf-qr-placeholder" },
                  qrLoading.value
                    ? t(props.panel, "panel.accounts.qrGenerating", "正在生成二维码…")
                    : status === "expired"
                      ? t(props.panel, "panel.accounts.qrExpired", "二维码已失效，请重新获取")
                      : t(props.panel, "panel.accounts.qrFailed", "二维码获取失败")),
          ]),
          h("div", { class: ["sf-login-status", `sf-login-status-${status}`] }, qrStatusText.value),
          h("p", { class: "sf-login-hint" }, t(props.panel, "panel.accounts.qrHint", "使用对应社区 App 扫码，并在手机上确认登录。")),
          status === "expired" || status === "error"
            ? h("button", {
                class: "sf-btn sf-primary",
                type: "button",
                disabled: qrLoading.value || qrSaving.value,
                onClick: retryQrLogin,
              }, t(props.panel, "panel.accounts.qrRetry", "重新获取"))
            : null,
          h("div", { class: "sf-login-actions" }, [
            h("button", {
              class: "sf-btn",
              type: "button",
              disabled: qrSaving.value,
              onClick: resetCredentialLogin,
            }, t(props.panel, "panel.common.cancel", "取消")),
          ]),
        ]);
      }

      function renderPasswordLogin() {
        return h("div", { class: "sf-login-form" }, [
          h("p", { class: "sf-login-hint" }, t(props.panel, "panel.accounts.passwordHint", "账号密码只用于本次换取 Token，不会保存密码。")),
          h("label", { class: "sf-field" }, [
            h("span", { class: "sf-field-label" }, t(props.panel, "panel.accounts.passwordPhone", "手机号 / 账号")),
            h("input", {
              class: "sf-input",
              value: passwordPhone.value,
              autocomplete: "username",
              disabled: passwordLoading.value,
              onInput: event => { passwordPhone.value = event.target.value; },
            }),
          ]),
          h("label", { class: "sf-field" }, [
            h("span", { class: "sf-field-label" }, t(props.panel, "panel.accounts.passwordValue", "密码")),
            h("input", {
              class: "sf-input",
              type: "password",
              value: passwordValue.value,
              autocomplete: "current-password",
              disabled: passwordLoading.value,
              onInput: event => { passwordValue.value = event.target.value; },
            }),
          ]),
          loginError.value ? h("div", { class: "sf-login-error" }, loginError.value) : null,
          h("div", { class: "sf-login-actions" }, [
            h("button", {
              class: "sf-btn",
              type: "button",
              disabled: passwordLoading.value,
              onClick: resetCredentialLogin,
            }, t(props.panel, "panel.common.cancel", "取消")),
            h("button", {
              class: "sf-btn sf-primary",
              type: "button",
              disabled: passwordLoading.value || !passwordPhone.value.trim() || !passwordValue.value,
              onClick: submitPasswordLogin,
            }, passwordLoading.value
              ? t(props.panel, "panel.accounts.loggingIn", "登录中…")
              : t(props.panel, "panel.accounts.passwordSubmit", "登录并保存")),
          ]),
        ]);
      }

      function renderSmsLogin() {
        const phone = smsPhone.value.trim();
        const phoneValid = isPhone(phone);
        const codeValid = /^\d{6}$/.test(smsCode.value.trim());
        const sessionReady = Boolean(
          smsSession.value
          && smsSessionUid.value === managedUid.value
          && smsSessionPhone.value === phone
        );
        return h("div", { class: "sf-login-form" }, [
          h("p", { class: "sf-login-hint" }, t(props.panel, "panel.accounts.smsHint", "先发送验证码，再输入收到的六位验证码。")),
          h("label", { class: "sf-field" }, [
            h("span", { class: "sf-field-label" }, t(props.panel, "panel.accounts.smsPhone", "手机号")),
            h("div", { class: "sf-sms-row" }, [
              h("input", {
                class: "sf-input",
                value: smsPhone.value,
                maxlength: 11,
                inputmode: "numeric",
                disabled: smsSending.value || smsSubmitting.value,
                onInput: event => updateSmsPhone(event.target.value),
              }),
              h("button", {
                class: "sf-btn",
                type: "button",
                disabled: !phoneValid || smsSending.value || smsSubmitting.value,
                onClick: sendSmsLoginCode,
              }, smsSending.value
                ? t(props.panel, "panel.accounts.smsSending", "发送中…")
                : sessionReady
                  ? t(props.panel, "panel.accounts.smsResend", "重新发送")
                  : t(props.panel, "panel.accounts.smsSend", "发送验证码")),
            ]),
          ]),
          h("label", { class: "sf-field" }, [
            h("span", { class: "sf-field-label" }, t(props.panel, "panel.accounts.smsCode", "短信验证码")),
            h("input", {
              class: "sf-input",
              value: smsCode.value,
              maxlength: 6,
              inputmode: "numeric",
              disabled: smsSending.value || smsSubmitting.value,
              onInput: event => { smsCode.value = event.target.value; },
            }),
          ]),
          smsNotice.value ? h("div", { class: "sf-login-note" }, smsNotice.value) : null,
          loginError.value ? h("div", { class: "sf-login-error" }, loginError.value) : null,
          h("div", { class: "sf-login-actions" }, [
            h("button", {
              class: "sf-btn",
              type: "button",
              disabled: smsSubmitting.value,
              onClick: resetCredentialLogin,
            }, t(props.panel, "panel.common.cancel", "取消")),
            h("button", {
              class: "sf-btn sf-primary",
              type: "button",
              disabled: !codeValid || !sessionReady || smsSubmitting.value,
              onClick: submitSmsLogin,
            }, smsSubmitting.value
              ? t(props.panel, "panel.accounts.loggingIn", "登录中…")
              : t(props.panel, "panel.accounts.smsSubmit", "提交并保存")),
          ]),
        ]);
      }

      function renderCredentialLogin() {
        const login = manageLogin.value;
        if (!login) return null;
        const title = login.kind === "qr"
          ? t(props.panel, "panel.accounts.qrTitle", "扫码获取 Token")
          : login.kind === "password"
            ? t(props.panel, "panel.accounts.passwordTitle", "账密获取 Token")
            : t(props.panel, "panel.accounts.smsTitle", "短信获取 Token");
        return h("div", {
          class: "sf-login-mask",
          onClick: () => {
            if (!qrSaving.value && !passwordLoading.value && !smsSubmitting.value) resetCredentialLogin();
          },
        }, [
          h("section", {
            class: "sf-login-dialog",
            role: "dialog",
            "aria-modal": "true",
            onClick: event => event.stopPropagation(),
          }, [
            h("header", { class: "sf-login-head" }, [
              h("div", {}, [
                h("span", { class: "sf-eyebrow" }, t(props.panel, "panel.eyebrow.token", "凭据")),
                h("h3", { class: "sf-login-title" }, title),
                h("p", { class: "sf-login-sub" }, `${labelFor(login.field)} · ${t(props.panel, "panel.accounts.loginSub", "获取并写回当前账号")}`),
              ]),
              h("button", {
                class: "sf-drawer-close",
                type: "button",
                disabled: qrSaving.value || passwordLoading.value || smsSubmitting.value,
                onClick: resetCredentialLogin,
              }, "×"),
            ]),
            h("div", { class: "sf-login-body" },
              login.kind === "qr"
                ? renderQrLogin()
                : login.kind === "password"
                  ? renderPasswordLogin()
                  : renderSmsLogin()),
          ]),
        ]);
      }

      function renderSettingsCard() {
        // 宿主只注入 vue/antd/ui 等运行时，没有把声明式表单暴露给插件，
        // 因此这里按 panel.groups 的 ComponentHint 自己渲染配置项。
        return renderConfigCard();
      }

      function renderOverviewCard() {
        return h("section", { class: "sf-card sf-overview-card" }, [
          h("div", { class: "sf-section-head" }, [
            h("div", {}, [
              h("span", { class: "sf-eyebrow" }, t(props.panel, "panel.eyebrow.overview", "运行概览")),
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
              h("p", {}, t(props.panel, "panel.coin.hint", "米游币每日任务已默认随米游社签到执行；失败只作为可选结果展示，不影响游戏签到完成判定。")),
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
                h("span", { class: "sf-eyebrow" }, t(props.panel, "panel.eyebrow.accounts", "社区账号")),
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
                h("span", { class: "sf-eyebrow" }, t(props.panel, "panel.eyebrow.sign", "签到")),
                h("h3", { class: "sf-card-title" }, t(props.panel, "panel.sign.title", "立即签到")),
              ]),
              h("div", { class: "sf-sign-actions" }, [
                editable.value ? renderForceCheck() : null,
                editable.value ? h("button", { class: "sf-btn sf-primary", disabled: signing.value, onClick: runSign }, signing.value ? t(props.panel, "panel.sign.running", "签到中…") : t(props.panel, "panel.sign.run", "开始签到")) : null,
              ]),
            ]),
            h("div", { class: "sf-result-summary" }, [
              h("span", { class: "sf-summary-chip" }, `${t(props.panel, "panel.sign.total", "结果")} ${resultSummary.value.total}`),
              h("span", { class: "sf-summary-chip sf-summary-ok" }, `${t(props.panel, "panel.sign.ok", "成功")} ${resultSummary.value.ok}`),
              h("span", { class: "sf-summary-chip sf-summary-bad" }, `${t(props.panel, "panel.sign.failed", "失败")} ${resultSummary.value.failed}`),
            ]),
            renderResults(),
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
              gachaGames.value.map(game => h("option", { value: game, key: game }, gameLabel(game)))),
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
              h("span", { class: "sf-tag", key: index }, t(props.panel, "panel.gacha.poolTag", "{name} · {total} 条 · 距上次六星 {pity}")
              .replace("{name}", pool.name || pool.pool || "")
              .replace("{total}", String(pool.total ?? 0))
              .replace("{pity}", String(pool.pity ?? "-"))))),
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
            h("button", { class: "sf-btn", disabled: !editable.value || tokenLoading.value, onClick: loadTokenStatus }, t(props.panel, "panel.token.status", "盘点状态")),
            h("select", { class: "sf-input sf-select", value: tokenAccount.value, onChange: event => { tokenAccount.value = event.target.value; } }, [
              h("option", { value: "" }, t(props.panel, "panel.token.selectAccount", "选择账号")),
              ...accounts.value.map(account => h("option", { value: account.uid, key: account.uid }, account.name)),
            ]),
            h("button", { class: "sf-btn", disabled: !editable.value, onClick: refreshToken }, t(props.panel, "panel.token.refresh", "刷新凭据")),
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
              h("button", { class: "sf-btn", disabled: !editable.value, onClick: sendLoginCode }, t(props.panel, "panel.token.sendCode", "发送验证码")),
              h("input", { class: "sf-input", value: loginCode.value, placeholder: t(props.panel, "panel.token.code", "短信验证码"), onInput: event => { loginCode.value = event.target.value; } }),
              h("button", { class: "sf-btn", disabled: !editable.value, onClick: submitLoginCode }, t(props.panel, "panel.token.submit", "提交登录")),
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
              }, `${t(props.panel, `panel.feature.${name}`, name)}: ${feature(name) === "ready" ? t(props.panel, "panel.common.ready", "已就绪") : t(props.panel, "panel.common.off", "未启用")}`)),
            ]),
          ]),
          h("div", { class: "sf-card" }, [
            h("div", { class: "sf-card-title" }, t(props.panel, "panel.result.title", "最近签到结果")),
            renderResults(),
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
        if (activeTab.value === "notes") return renderNotesTab();
        if (activeTab.value === "gacha") return renderGachaTab();
        if (activeTab.value === "token") return renderTokenTab();
        return renderAccountsTab();
      }

      onMounted(async () => {
        refreshConfig();
        await loadCore();
        if (feature("gacha") === "ready") await loadGachaGames();
        if (feature("token") === "ready") await loadTokenStatus();
      });

      onUnmounted(() => {
        // 离开页面时清掉扫码计时器并作废当前轮次，避免在途异常继续排下一次。
        resetCredentialLogin();
      });

      // 宿主每次重载配置（保存回读、切换激活、切语言）都会推进 revision。
      // 这里只重设基线，绝不静默丢掉用户还没保存的改稿。
      watch(() => props.panel.configRevision.value, refreshConfig);
      watch(() => props.panel.values.value, refreshConfig);

      return () => {
        const tabs = [
          ["accounts", "panel.tabs.accounts", "账号与设置"],
          ["notes", "panel.tabs.notes", "便笺"],
          ["gacha", "panel.tabs.gacha", "抽卡"],
          ["token", "panel.tabs.token", "Token"],
        ];
        // 宿主的插件页面没有额外包裹元素，面板样式靠这层根节点定作用域。
        return h("div", { class: "mas-plugin-root", "data-plugin-id": "signflow" }, [
          h("div", { class: "signflow-panel" }, [
          h("header", { class: "sf-hero" }, [
            h("div", { class: "sf-hero-main" }, [
              h("div", { class: "sf-logo" }, [h("span", {}, "S")]),
              h("div", { class: "sf-hero-copy" }, [
                h("span", { class: "sf-eyebrow" }, t(props.panel, "panel.eyebrow.footer", "SIGNFLOW · 游戏社区")),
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
          managedAccount.value ? renderManageDrawer() : null,
          manageLogin.value ? renderCredentialLogin() : null,
          ]),
        ]);
      };
    },
  });
})();
