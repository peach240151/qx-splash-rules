# QX-Splash-AdBlock · Shadowrocket（小火箭）版

由本仓库的 QX 综合去开屏规则（hwind2021 + 墨鱼去开屏2.0 + 神机/DivineEngine + 番茄小说 + AWAvenue）转换而来的 **Shadowrocket 原生格式**。

规模：规则 **1735** 条｜URL 重写 **644** 条｜MITM 主机 **468** 个。

## 文件说明

| 文件 | 用途 |
|---|---|
| `Shadowrocket-Global.conf` | **分组完整版**（推荐）。含加密 DNS、海外、直连、AI 分流与地区策略组、`RULE-SET` 去广告、URL 重写与 MITM，`FINAL,Gateway`。 |
| `Shadowrocket-Lite.conf` | **分组轻量版**。含加密 DNS、海外、直连、AI 分流与地区策略组、`RULE-SET` 去广告，无重写与 MITM，不解密流量。 |
| `Shadowrocket-AdBlock.conf` | **纯去广告完整配置**。含 `[General]` / `[Rule]` / `[URL Rewrite]` / `[MITM]`，默认 `FINAL,DIRECT`（不接管代理）。 |
| `Shadowrocket-AdBlock.list` | **纯规则集**（1735 条，Surge/Shadowrocket 规则格式，全部 `REJECT`，IPv6 使用标准 `IP-CIDR6`）。用于远程 `RULE-SET` 订阅。 |
| `Shadowrocket-AdBlock.module` | **去开屏模块**。仅含 URL 重写与 MITM（`%APPEND%` 合并，不覆盖已有主机名），适合已有自用配置的用户。 |

## 分组选节点

先添加节点并将全局路由设为「配置」。分组版的 Gateway 默认选 PROXY（首页当前节点），也可以改用手选 Manual、自动测速 Fastest、故障切换 Failover 或地区组。AI 选择 AINodes、Overseas 选择 OverseasNodes 后可分别指定不同节点，也可直接选择港/日/新/美地区组。地区组按节点名称匹配，未匹配时使用手选。国内网站及局域网默认直连。

配置启用 IPv6 但不优先使用。加密 DNS 不可用时会回退到普通 DNS。更新订阅列表仅更新拦截规则，修改组和内联重写需要更新配置。

## 导入方式

### 方式 A：直接导入完整配置（最省事）
1. Shadowrocket → 底部「配置」→ 右上角 `+` → 「从 URL 下载」或「从文件导入」。
2. 填分组完整版 `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-Global.conf`（轻量版换为 `Shadowrocket-Lite.conf`，纯去广告版换为 `Shadowrocket-AdBlock.conf`）。
3. 选中该配置 → 设为活动配置。
4. 想「秒跳过」广告：首页 → 设置 → **MITM** → 开启 → 生成/安装证书 → 到 iOS「设置 → 通用 → 关于本机 → 证书信任设置」里信任该证书。

### 方式 B：只加规则订阅（保留你自己的代理）
在你当前配置的 `[Rule]` 段加入一行（Shadowrocket 支持远程规则集）：
```
RULE-SET,https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-AdBlock.list,REJECT
```
或把 `Shadowrocket-AdBlock.list` 里的规则行直接粘贴进 `[Rule]`。

### 方式 C：导入去开屏模块（推荐给已有配置）
Shadowrocket → 底部「配置」→「模块」→ 右上角 `+` → 填入 `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-AdBlock.module`（使用 `%APPEND%` 合并主机名，不会覆盖你原有的 MITM 列表）。

## 重要注意事项

1. **HTTPS 重写**需要开启 MITM 并信任证书。明文 HTTP 重写不需要证书，Lite 无重写。
2. **QX 专用动作已剔除，MITM 同步收拢**：QX 才支持的 `script-*` / `response-body` / `response-header` / `jsonjq-*` / `request-body` 等动作，Shadowrocket 不兼容，构建时按**白名单**（`reject` / `reject-200` / `reject-img` / `reject-dict` / `reject-array`）过滤并转为原生 `<pattern> - <action>` 语法，已剔除 **32** 条，其余 **644** 条重写正常；`[MITM]` 仅保留这些重写实际需要的 HTTPS 主机，不再为已剔除的 QX 脚本多做 TLS 解密。
3. **动作沿用 Surge 语法**：`reject` / `reject-200` / `reject-img` / `reject-dict` 等为 Surge/Shadowrocket 通用写法；若极个别旧版 Shadowrocket 报错，可统一替换为 `reject`。
4. **`FINAL,DIRECT` 表示不接管代理**：想要科学上网，请把 `FINAL,DIRECT` 改成你的策略组/节点，或改用你自己的主配置 + 方式 B/C 叠加去广告。
5. **安全性**：MITM 会解密这些域名的流量；已剔除银行/政务/医疗/支付/证券/邮箱/SSO/网盘等敏感域名（见 `NOTICE.md`）。
6. **自动更新**：`shadowrocket/` 下所有文件均由 GitHub Actions 每天 04:00（UTC+8）跟随上游重建并提交。`Shadowrocket-Global.conf` 与 `Shadowrocket-Lite.conf` 通过 `RULE-SET` 自动拉取最新去广告规则。
7. **授权**：规则数据版权归各上游作者，详见仓库根目录 `NOTICE.md` 与 `LICENSE`。墨鱼原项目禁止公众号/自媒体转载。

## 与 QX 版的字段映射

| QX 写法 | Shadowrocket 写法 |
|---|---|
| `HOST,example.com,REJECT` | `DOMAIN,example.com,REJECT` |
| `HOST-SUFFIX,example.com,REJECT` | `DOMAIN-SUFFIX,example.com,REJECT` |
| `HOST-KEYWORD,ads,REJECT` | `DOMAIN-KEYWORD,ads,REJECT` |
| `IP-CIDR,1.2.3.0/24,REJECT` | `IP-CIDR,1.2.3.0/24,REJECT,no-resolve` |
| `IP6-CIDR,...,REJECT` | `IP-CIDR6,...,REJECT,no-resolve` |
| `[rewrite_local]` + `pattern url reject` | `[URL Rewrite]` + `pattern - reject`（Surge/Shadowrocket 原生语法） |
| `[mitm] hostname = ...` | `[MITM] hostname = ...` |
