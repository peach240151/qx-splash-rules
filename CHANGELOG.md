# 更新记录 / Changelog

## 2026-12-26 客户端兼容与独立节点

- QX 四份配置遵循随应用分发的示例段落顺序，局域网 IP 使用三字段。此前推断的导入报错根因仍待客户端复现。
- 八个服务可分别选节点，增加四地区、测速与故障切换。Shadowrocket 分组版改用 Gateway，默认跟随 PROXY。
- QX 统一 DoH 和局域网解析，Shadowrocket 分组版支持 IPv6。原始上游直订保留。
- 合并快照移除 9 条不限域名的重写，将 9 个通配条目收窄为 18 个具体主机，JS 使用固定提交。
- 新增 scripts/policies.py、跨客户端配置测试与验收清单。

## 2026-12-24 QX 策略组兼容性调整

- 修复 `QX-Lazy-Global.conf` / `QX-Lazy-Global-Local.conf` 中重定义 QX 内置策略名 `proxy`，以及在 `[policy]` 中混用候选策略名与 `server-tag-regex` 可能引发的导入问题；改用独立的 `static=Nodes, server-tag-regex=.+` 供各服务组引用。
- 修复 `QX-Pro.conf` / `QX-Lite.conf` 中混用候选策略名与 `resource-tag-regex` 的问题，拆出 `static=Manual, resource-tag-regex=^Airport$`，并补齐标准配置段落。
- 在 `scripts/validate.py` 与 `tests/test_release.py` 增加 QX `[policy]` 严格语法校验。

## 2026-12-24 Shadowrocket 优化

- 修复 `Shadowrocket-AdBlock.list` 与 `Shadowrocket-AdBlock.conf` 中 IPv6 规则误用 QX 语法 `IP6-CIDR` 的问题，统一改为 Shadowrocket/Surge 标准的 `IP-CIDR6`。
- 升级 Shadowrocket `[General]` 配置，启用加密 DNS（阿里/腾讯 DoH）与回退 DNS，补齐局域网与 IPv6 `skip-proxy` 网段并移除冗余子网 `172.20.0.0/14`。
- 新增 `shadowrocket/Shadowrocket-Global.conf`（分组完整版）、`shadowrocket/Shadowrocket-Lite.conf`（分组轻量版）与 `shadowrocket/Shadowrocket-AdBlock.module`（`%APPEND%` 去开屏模块）。
- 同步扩充 `scripts/validate.py`、`tests/test_release.py` 与文档。

## 2026-12-24 原版懒人配置新增独立策略组

- 两份懒人配置共用八个服务组，保留 proxy 兜底。原版新增 QX-Lazy-Services.list，三订阅版内联服务规则。
- 旧用户需重新下载配置并迁移自己的订阅。原有广告、重写、MITM 与 DNS 设置保留。

## 2026-12-24 分组配置与更新保护

- 增加 Pro、Lite 和共用的 QX-Service.list，保留原有订阅。
- 新增 allowlist.txt、上游健康检查、规则降幅保护和更新摘要。断源或镜像缺失时停止发布。
- 日常同步不再清理 JS 镜像。手动刷新脚本只生成审核包。扩充登录域名保护，修正小火箭统计。
- 将工作流校验移入 scripts/validate.py，增加离线回归测试。

## 2026-12-24 移除运营商广告规则源

- 删除 `QX-Carrier-Ads.list`（原 22 条运营商广告/统计 HOST-SUFFIX 规则，来自 anti-AD 与 wscdns）。
- `scripts/build.py` 不再加载该文件，合并快照 `QX-Splash-AdBlock.list` / `shadowrocket/*` 随之移除其独有规则（其他上游仍命中的域名照常保留）。
- `QX-Lazy-Global.conf` 的 `[filter_remote]` 移除 `运营商广告` 订阅项（原指向本仓库 `QX-Carrier-Ads.list`）。
- 同步更新 `README.md`、`shadowrocket/README.md` 的规则来源说明。

## 2026-12-24 分流改进：`[filter_local]` 分层（国内直连 / 直连白名单 / 海外代理）

- 两份懒人配置 `QX-Lazy-Global.conf` / `QX-Lazy-Global-Local.conf` 的 `[filter_local]` 从原来的「局域网 + `geoip, cn, direct` + `final, proxy`」升级为五层分流，由 `scripts/build.py` 的 `routing_local_rules()` 统一生成，`emit()` 同时刷新两份配置（CI 校验一致）：
  1. **本机 / 局域网直连**：补齐 `lan` / `home.arpa` / `localdomain`、`169.254.0.0/16`、`255.255.255.255/32`、`::1/128`、`fc00::/7`（IPv6 ULA）、`ff00::/8`（IPv6 组播），所有 IP 规则加 `no-resolve`，不再为 IP 规则触发 DNS 解析。
  2. **国内域名直连**（90 条）：`.cn` 后缀 + 腾讯 / 微信、阿里 / 蚂蚁、字节跳动、百度、网易、哔哩哔哩、微博、电商、本地生活、手机硬件、社区资讯，命中即直连、免本地 DNS 解析。
  3. **直连白名单**（28 条）：Apple、Microsoft（Windows 更新 / Office / Bing / Xbox）、Steam 下载 —— 境外但国内可直连 / 大流量下载，走直连省代理流量。
  4. **海外域名走 `proxy`**（142 条）：Google / YouTube、Meta / Instagram / WhatsApp、X、Telegram、GitHub、AI 服务（OpenAI / Anthropic / HuggingFace）、维基 / Reddit / Discord、流媒体 / 音乐、社交 / 通讯、开发 / 云服务、国际媒体 —— 域名规则先于 `geoip` 命中，域名直接交给节点解析，既免本地 DNS 解析，也避免本地 DNS 被污染返回国内 IP 后被 `geoip, cn` 误判成直连。
  5. **兜底**：`geoip, cn, direct` → `final, proxy` 不变。
- 重构：`emit()` 里内联的懒人配置模板抽成 `render_lazy_local_conf()`；新增 `LAN_DOMAINS` / `LAN_CIDRS` / `LAN6_CIDRS` / `CN_DIRECT_GROUPS` / `DIRECT_OVERSEAS_GROUPS` / `PROXY_DOMAIN_GROUPS` 常量集中维护分流域名。
- CI 校验新增（4c）：两份配置的 `[filter_local]` 必须与 `build.routing_local_rules()` 一致；拒绝重复域名、同域双策略、父子后缀冲突，以及格式错误的 `host-suffix` / `ip-cidr` / `ip6-cidr` 规则。
- `README.md` 新增「四、分流策略（`[filter_local]` 分层）」说明与维护方法。

## 2026-12-16 删除三订阅直连版 QX-Lazy-Local.conf
- 删除「懒人配置·三订阅直连版」`QX-Lazy-Local.conf`，并移除 `scripts/build.py` 的生成逻辑、`.github/workflows/sync-upstream.yml` 的对应校验与 `README.md` 的订阅地址及说明。

## 2026-12-16 删除无节点懒人配置 QX-Lazy.conf
- 删除无节点版 `QX-Lazy.conf`（原「懒人配置（无节点，装了就能用）」）；海外分流版 `QX-Lazy-Global.conf` 保留。
- 同步移除 README 中该文件的订阅地址与相关说明。

## 2026-12-16 `QX-Lazy.conf` / `QX-Lazy-Global.conf` 改回上游链接
- 两个懒人配置恢复直连各家上游原始订阅：hwind2021 的 Splash-Killer.list / BlockHttpDNS.list / AdBlock-Splash.conf、ddgksf2013 的 StartUpAds.conf、HengLiu2282/DivineEngine 的 Advertising.list / Advertising.conf、zqzess 的 FanQieNovel.snippet / qxrewrite、TG-Twilight 的 AWAvenue-Ads-Rule-QuantumultX.list，并保留本仓库的 QX-Carrier-Ads.list 与 QX-MITM-Hosts.conf；QX-Lazy-Global.conf 仍带 ConnersHua 四条分流。
- `QX-Lazy.conf` 重新加入 `resource_parser_url`（`opt-parser=true` 的上游规则需要）；`QX-Lazy-Local.conf` / `QX-Lazy-Global-Local.conf` 的三订阅本仓库快照版保持不变。
- 同步更新 README 的订阅说明与更新机制表述。

## 2026-12-14 `QX-Lazy-Local` / `QX-Lazy-Global-Local` 改为三订阅懒人配置
- 将 `QX-Lazy-Local.conf`（国内直连 `final, direct`）与 `QX-Lazy-Global-Local.conf`（海外分流 `final, proxy`）从全量内联单文件改为**分流 / 重写 / MITM 三条本仓库订阅地址**：
  - `[filter_remote]`：`QX-Splash-AdBlock.list`（分流）
  - `[rewrite_remote]`：`QX-Splash-Rewrite.conf`（重写）+ `QX-MITM-Hosts.conf`（MITM 主机，自带占位重写由 QX 自动合并 `hostname`）
- 保留 `[general]` 中的 `resource_parser_url`，清空 `[filter_local]` 内联广告条、`[rewrite_local]` 与 `[mitm]` 内联 `hostname`，不订阅任何第三方上游规则。
- 同步更新 `scripts/build.py`、`.github/workflows/sync-upstream.yml`（精确校验 3 条本仓库订阅、`resource_parser_url`、结尾策略与零残留内联）与 `README.md`。

## 2026-12-14 本地单文件版内置资源解析器
- 按需求给两个本地单文件版 `QX-Lazy-Local.conf` / `QX-Lazy-Global-Local.conf` 的 `[general]` 增加 `resource_parser_url`（KOP-XIAO `resource-parser.js`，pin commit），用于解析远程资源版本。`[filter_remote]` / `[rewrite_remote]` 仍为空，规则与重写依旧零远程依赖；该解析器可选、删除不影响分流/重写。
- CI 校验相应放宽：允许且仅允许这一条已知 `resource_parser_url`，其他任意远程 JS 一律拦截。

## 2026-12 全量重构（按审计建议）

### 生成器 `scripts/build.py`
- **修复 `_tok()` / `_toks()` 主机解析**：正确剥离端口（`:8083` / `\:8081` / `:\d{4}`），不再粗暴删除反斜杠（保留 `\d`/`\w` 转义），不在主机量词 `?` 处误截断（彻底根除 `ads.` 残缺 token），优先展开 `(a|b)` 交替，并支持 `.*domain.tld`、未转义点、可选路径分组 `(\/v\d)?` 与主机后紧接 `.*` 的写法 → 原本漏解析的 54 条带域名重写现已纳入 MITM 收敛与死规则检测。
- **通配主机匹配改用 `fnmatch`**：正确识别中段 `*` 与 `?`（如 `api*.futunn.com`、`mage*.if.qidian.com`、`pic?.ajkimg.com`），自动剔除被通配覆盖的冗余精确主机。
- **纯 `http://` 重写免 MITM**：仅在规则可能匹配 HTTPS 时才纳入 MITM 候选，不再为纯明文 HTTP 重写增加 TLS 解密面。
- **修复 `dedupe_filter()` 方向错误**：`HOST-KEYWORD` 绝不再因“能被 HOST-SUFFIX 命中”而被删（那是收窄拦截的错误方向）；仅删除被更宽规则完全覆盖的冗余 `HOST` / `HOST-SUFFIX`（行为等价）。共去重 371 条冗余分流条目。
- **零风险死规则清理**：删除「主机已被分流 `REJECT`」或「主机命中安全策略」的重写共 106 条 —— 这些规则本就永不触发，删除前后行为一致；并预建分流索引避免重复构集合。
- **MITM 主机收敛 + 补全**：只保留“确实有未拦截 HTTPS 重写需要解密”的域；对仍有活重写的具体主机自动补全（本次补 52 个）。被分流拦截的 16 个主机、prune 收敛 278 个已剔除。
- **安全过滤加固**：新增按 DNS 标签识别 `bank` / `pay`（如 `zjmbank`、`waitwaitpay`），并把 `medlive` / `medsci` / `dxy` 等医疗域纳入排除，避免 MITM 银行、支付、医疗域名；同时 hostname 令牌做语法校验。
- **`dict.js` 用原生动作替代**：`$done({body:'{}'})` 等价 `url reject-dict`，改为原生动作，免 JS 引擎且多客户端生效。
- **剔除无关规则（修复转义点漏网）**：匹配前还原 `\.` 并核对解析后的主机令牌，可靠剔除 `testflight.apple.com`、`beta-api.crunchyroll.com`、`itunes.apple.com`（共 3 条）。
- **精准正则修复**：`fix_regex()` 仅修复紧跟 `\w`/`\d`/`\s` 后的非法 `-`（不再误伤 `[0-9]`/`[a-z]` 等合法范围）；顺手修复上游 `\s.youtube.com` 误转义与末尾 `/*` 写法；为以 `https?://` 开头但漏锚点的规则补 `^`。
- **第三方 JS 镜像供应链加固 + 孤儿清理**：日常构建**只读** `scripts/js/`，绝不静默覆盖；仅 `QX_SYNC_JS=1` 时刷新，需人工审核；自动清理未被任何活重写引用的孤儿脚本（本次移除 `pinganads.js`）。
- **抓取健壮性**：10 个上游并行抓取 + 重试；单一非核心源（墨鱼）临时失败可降级构建，不再整次同步失败。
- **README 数字自动维护**：统计行改为可被构建稳定重写的格式，修复原来 7 条正则全部匹配 0 行的问题。

### 产物
- `QX-Splash-AdBlock.list`：1745 条（原 1830，去重后等价）。
- `QX-Splash-Rewrite.conf`：685 条。
- `QX-MITM-Hosts.conf`：472 个主机（原 418）。
- `QX-Lazy-Local.conf`：新增纯本地单文件懒人配置，全量内联 1745 条分流规则、669 条 QX 原生重写与 467 个收敛 MITM 主机，零 `[filter_remote]` / `[rewrite_remote]`、零远程脚本或上游链接，离线导入即用。
- `QX-Lazy-Global-Local.conf`：新增**海外分流·本地单文件**版，同样全量内联 1745 条分流规则 / 669 条原生重写 / 467 个 MITM 主机、零上游或远程链接；默认 `final, proxy`（国内 `geoip,cn` 直连、其余走代理），机场订阅与 `proxy` 策略组由用户自填。
- `shadowrocket/Shadowrocket-AdBlock.conf`：规则 1745 + 重写 653（**按白名单**只保留 `reject`/`reject-200`/`reject-img`/`reject-dict` 并转为原生 `<pattern> - <action>` 语法，剔除 32 条 QX 专用动作；`[MITM]` 独立收拢至 459 个主机；`dns-server` 替换 `114.114.114.114` 为 `180.184.1.1`）。
- `QX-Lazy.conf` / `QX-Lazy-Global.conf`：改为只订阅本仓库合并快照，不再直连上游、不再重复订阅 MITM 主机；`QX-Lazy.conf` 移除不再需要的 `resource_parser_url`。

### 自动化
- 工作流构建后**校验步骤**全面加固：校验 Shadowrocket 原生重写语法与零 QX 动作泄漏、QX 重写正则与坏字符类、零 offtopic 泄漏、MITM 主机合法性与零敏感域、JS 镜像完整且无孤儿、以及 README 统计数字一致性；两个本地单文件版（`QX-Lazy-Local.conf` / `QX-Lazy-Global-Local.conf`）均校验零远程/上游链接、内联分流条数与快照一致、结尾分别为 `final, direct` / `final, proxy`。
- `workflow_dispatch` 新增 `sync_js` 开关用于人工刷新脚本镜像。
