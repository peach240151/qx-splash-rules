# QX-Splash-AdBlock · 配置方法

一份面向 **Quantumult X** 与 **Shadowrocket** 的开屏广告拦截规则集（聚合 hwind2021 / 墨鱼 / 神机 DivineEngine / 运营商广告 / 番茄小说 / AWAvenue）。

## 零、规则规模

每日由 GitHub Actions 重建合并快照：共去重分流规则 **1744** 条（HOST 923 / HOST-SUFFIX 722 / HOST-KEYWORD 34 / IP-CIDR 60 / IP6-CIDR 4 / USER-AGENT 1），URL 重写 **685** 条，MITM 主机 **472** 个。

规则来源与许可见 [NOTICE.md](NOTICE.md)，版本更新记录见 [CHANGELOG.md](CHANGELOG.md)。

## 一、Quantumult X

### 订阅地址

| 用途 | 地址 |
|---|---|
| 懒人配置（无节点，装了就能用） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Lazy.conf` |
| 懒人配置·三订阅直连版（分流/重写/MITM 三条本仓库订阅，内置资源解析器） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Lazy-Local.conf` |
| 懒人配置·海外分流版（需机场订阅） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Lazy-Global.conf` |
| 懒人配置·三订阅海外分流版（分流/重写/MITM 三条本仓库订阅，内置资源解析器，机场订阅自填） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Lazy-Global-Local.conf` |
| 分流规则快照（无需 MITM） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Splash-AdBlock.list` |
| 重写规则快照（需 MITM，末尾自带主机名） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Splash-Rewrite.conf` |
| MITM 主机名清单（可选单独订阅） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-MITM-Hosts.conf` |

### 配置步骤

**方式 A · 一键导入懒人配置（推荐）**

1. QX → 右下角「风车」→「配置文件」→ 右上角 `+` →「从 URL 下载」→ 粘贴上面的懒人配置链接：
   - 国内纯去广告：`QX-Lazy.conf`（直连各家上游订阅），或带独立 MITM 订阅与资源解析器的 `QX-Lazy-Local.conf`（分流 + 重写 + MITM 三条订阅）。
   - 海外走代理：`QX-Lazy-Global.conf`（直连上游订阅 + 附带 ConnersHua 国内外分流），或仅订本仓库三条地址、靠 `geoip,cn` 直连 + `final, proxy` 的精简版 `QX-Lazy-Global-Local.conf`。
2. 想让「秒跳过」生效：设置 → MITM → 开启 → 安装并信任证书（懒人配置均已订阅 `QX-MITM-Hosts.conf` 主机名清单，QX 会自动合并，无需再单独导入主机名）。

**方式 B · 只订阅快照**

1. 风车 →「配置文件」→ 右上角 `+` →「远程资源」→ 类型选「分流规则」→ 填 `QX-Splash-AdBlock.list` → 策略保持 `REJECT` → 保存后长按该资源更新（无需 MITM）。
2. 需要重写再添一条「重写规则」→ 填 `QX-Splash-Rewrite.conf`（主机名已写在文件末尾，QX 会自动合并，不用再手动导入）→ 设置 → MITM → 开启并信任证书。

### 注意

- ⚠️ 导入「整份配置」会**替换你现有的全部配置**（节点、策略组、分流等），导入前先长按现有配置导出备份。只想合并规则：把 `[filter_remote]`、`[rewrite_remote]`、`[mitm]` 三段复制进你自己的 `.conf`。
- **`QX-Lazy.conf` / `QX-Lazy-Global.conf` 直接订阅上游原始链接**（hwind 的 Splash-Killer / BlockHttpDNS / AdBlock-Splash、墨鱼 StartUpAds、神机 Advertising、番茄 FanQieNovel、AWAvenue，并附带本仓库的 `QX-Carrier-Ads.list` 运营商广告与 `QX-MITM-Hosts.conf` MITM 主机名）；上游规则未做本仓库的安全过滤与去重。`QX-Lazy-Local.conf` / `QX-Lazy-Global-Local.conf` 则只订阅本仓库合并快照。`[server_remote]` 默认为空，海外分流版请填入你自己的机场订阅，否则海外无节点可用。
- **`QX-Lazy-Local.conf`（国内直连）/ `QX-Lazy-Global-Local.conf`（海外分流）为三订阅懒人配置**：显式订阅本仓库的**分流（`QX-Splash-AdBlock.list`）+ 重写（`QX-Splash-Rewrite.conf`）+ MITM 主机（`QX-MITM-Hosts.conf`）**三条地址，并在 `[general]` 内置 `resource_parser_url` 资源解析器，不订阅任何第三方上游规则。
- **三订阅海外分流版** `QX-Lazy-Global-Local.conf` 默认 `final, proxy`（国内 `geoip,cn` 直连、其余走代理），**机场落点需你在 `[server_remote]` 自填订阅、并在 `[policy]` 定义名为 `proxy` 的策略组**（或把 `final` 改成你的策略名）；未填则代理不可用，但去广告规则仍生效。
- 国内直连版与海外分流版互相独立，按需择一导入即可。
- 不想解密流量可只用分流（方式 B 第 1 步），或把 `[rewrite_remote]` 各条 `enabled` 改为 `false`。

## 二、Shadowrocket（小火箭）

| 文件 | 用途 |
|---|---|
| `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-AdBlock.conf` | 完整配置，直接导入（含 `[General]`/`[Rule]`/`[URL Rewrite]`/`[MITM]`，`FINAL,DIRECT` 纯去广告） |
| `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-AdBlock.list` | 规则集，用于 `RULE-SET` 远程订阅 |

导入步骤与注意事项见 [shadowrocket/README.md](shadowrocket/README.md)。

## 三、更新机制

- **懒人配置 / 快照订阅**：所有订阅条目均带 `update-interval=86400`，QX / Shadowrocket 每天自动拉取最新版，导入后无需重新导入：`QX-Lazy.conf` / `QX-Lazy-Global.conf` 直连各家上游原始链接，`QX-Lazy-Local.conf` / `QX-Lazy-Global-Local.conf` 与快照订阅指向本仓库合并快照。
- **仓库快照重建**：`QX-Splash-AdBlock.list` / `QX-Splash-Rewrite.conf` / `QX-MITM-Hosts.conf` 及 Shadowrocket 两件，由 GitHub Actions 每天 04:00（UTC+8）重新合并上游生成并提交。
- **三订阅懒人配置同步**：`QX-Lazy-Local.conf` 与 `QX-Lazy-Global-Local.conf` 随每日构建同步更新头部统计与订阅校验，导入后每天自动拉取最新分流、重写与 MITM 主机清单。
- **脚本防投毒**：快照里引用的第三方 JS 已镜像到 `scripts/js/`（见 [NOTICE.md](NOTICE.md)）。日常构建**只读**这些已提交镜像，不会自动覆盖；确需刷新上游脚本时，手动运行工作流并勾选 `sync_js`（或本地 `QX_SYNC_JS=1 python scripts/build.py`）后人工审核改动，避免上游被篡改时静默上线。

---

## 数据来源与致谢

- [hwind2021/QuantumultX-AdBlock-CN](https://github.com/hwind2021/QuantumultX-AdBlock-CN)（Splash-Killer / BlockHttpDNS / AdBlock-Splash / MITM，每日更新）
- [ddgksf2013/ddgksf2013](https://github.com/ddgksf2013/ddgksf2013) · [墨鱼去开屏 2.0 / StartUpAds.conf](https://ddgksf2013.top/rewrite/StartUpAds.conf)（已抓包 400 余应用去开屏）
- 神机 DivineEngine（原仓库已下架，采用镜像 [HengLiu2282/DivineEngine](https://github.com/HengLiu2282/DivineEngine) 的 `Quantumult/*/Guard/Advertising` 系列）
- [Orz-3/QuantumultX · Orz-3.conf](https://github.com/Orz-3/QuantumultX/blob/master/Orz-3.conf)（懒人配置结构参考）
- [ConnersHua/RuleGo](https://github.com/ConnersHua/RuleGo)（国内外分流规则）
- [zqzess/rule_for_quantumultX](https://github.com/zqzess/rule_for_quantumultX)（番茄小说去广告 FanQieNovel.snippet / qxrewrite）
- [TG-Twilight/AWAvenue-Ads-Rule](https://github.com/TG-Twilight/AWAvenue-Ads-Rule)（AWAvenue 秋风广告规则·完整版：广告 + 隐私埋点 + 不受欢迎；GPL-3.0，仅作规则聚合引用，见 [NOTICE.md](NOTICE.md)）
- 运营商广告/统计域名：从 [privacy-protection-tools/anti-AD](https://github.com/privacy-protection-tools/anti-AD) 的 anti-ad-domains.txt 筛出，另含常见 DNS 劫持域名 `wscdns.com/.net`
- 上游：[blackmatrix7/ios_rule_script](https://github.com/blackmatrix7/ios_rule_script)、[privacy-protection-tools/anti-AD](https://github.com/privacy-protection-tools/anti-AD)

> 墨鱼原项目声明：**本库内容禁止公众号、自媒体进行任何形式的转载或发布**，此处仅作个人使用规则的合并引用。规则数据版权归各上游作者，详见 [NOTICE.md](NOTICE.md) 与 [LICENSE](LICENSE)。

## 免责声明

- 本项目仅供学习交流，规则数据均来自公开开源项目。
- 请在遵守当地法律法规的前提下使用，请勿用于商业或违法用途。
- 广告是许多免费服务的主要收入来源，如认可某 App，建议加入白名单或购买会员支持开发者。
- 使用本规则可能导致部分 App 功能异常，请自行判断风险。
