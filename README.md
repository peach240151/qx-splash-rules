# QX-Splash-AdBlock · 配置方法

一份面向 **Quantumult X** 与 **Shadowrocket** 的开屏广告拦截规则集（聚合 hwind2021 / 墨鱼 / 神机 DivineEngine / 番茄小说 / AWAvenue）。

## 零、规则规模

每日由 GitHub Actions 重建合并快照：共去重分流规则 **1732** 条（HOST 929 / HOST-SUFFIX 704 / HOST-KEYWORD 34 / IP-CIDR 60 / IP6-CIDR 4 / USER-AGENT 1），URL 重写 **685** 条，MITM 主机 **472** 个。

规则来源与许可见 [NOTICE.md](NOTICE.md)，版本更新记录见 [CHANGELOG.md](CHANGELOG.md)。

## 一、Quantumult X

### 新版分组配置

| 版本 | 功能 | 导入地址 |
|---|---|---|
| Lite 轻量版 | 分组、加密 DNS、域名和 IP 拦截。无重写、脚本或 MITM，保留 UDP 443 | [QX-Lite.conf](https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Lite.conf) |
| Pro 完整版 | 增加重写与 MITM 主机订阅，阻止 UDP 443 以便兼容 HTTPS 重写 | [QX-Pro.conf](https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Pro.conf) |

1. 先导出当前配置备份。将上表链接作为新配置导入，切换前在本机修改 `[server_remote]`，去掉示例行开头的 `#`，换成自己的 QX 节点订阅地址，保留 `tag=Airport`。请勿把含密钥的地址提交到仓库。
2. 更新节点和规则资源，检查 `Failover` 下有可用节点。它按顺序选择可用节点。各组可单独选择节点，Apple、Games、Downloads 另有直连选项。使用测速时，在配置中将 `NodeA` 和 `NodeB` 换为实际节点名，取消 `url-latency-benchmark` 行的注释，在需要的策略组中加入并选中 `Fastest`。活跃时按 600 秒间隔测速，容差 50 毫秒。
3. 两版共用 [QX-Service.list](QX-Service.list)，**不要强制指定 REJECT**。它先列出广告规则，再按域名细分 AI、Apple、Media、Telegram、Dev、Games、Downloads、Overseas 和国内直连，未匹配流量由本地 GeoIP 和 Default 处理。Telegram 仅按域名分组，直接使用 IP 的连接走兜底策略。
4. 新版默认用阿里 DoH，`.cn` 子域用腾讯 DoH，局域网后缀用系统 DNS。网络不支持 DoH 时可调整 `[dns]`。Pro 的 HTTPS 重写需另行开启 MITM 并信任证书，启用前请阅读 [脚本说明](NOTICE.md)。不需要解密时可选 Lite。

### 误拦和更新保护

- 维护者可在 [allowlist.txt](allowlist.txt) 每行填写一个域名并重建。仅移除同名 HOST 和 HOST-SUFFIX 广告规则，后者也影响其子域。父域或关键词仍会拦截时，构建停止并提示。此功能适用于仓库合并快照，不修改第三方订阅或重写。
- 每个上游都需通过解析条数检查。分流、重写、MITM 任一类别丢失超过上次快照的 15% 时停止发布，即使同时新增大量规则也会触发。阈值见 `scripts/build.py`。上游确有大规模调整时请先审核差异。
- GitHub Actions 的运行摘要列出增删、去重、上游解析和直连覆盖数量。发布前检查失败时，线上继续使用上一次成功版本。已发布后发现误拦可回退对应提交并修正规则源。
- 本地依次运行 `python3 scripts/build.py`、`python3 scripts/validate.py`、`python3 -m unittest discover -s tests`。分组模板改动需要重新导入配置，规则资源随订阅更新。

### 原版订阅地址

| 用途 | 地址 |
|---|---|
| 懒人配置·海外分流版（需机场订阅） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Lazy-Global.conf` |
| 懒人配置·三订阅海外分流版（分流/重写/MITM 三条本仓库订阅，内置资源解析器，机场订阅自填） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Lazy-Global-Local.conf` |
| 分流规则快照（无需 MITM） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Splash-AdBlock.list` |
| 重写规则快照（需 MITM，末尾自带主机名） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Splash-Rewrite.conf` |
| MITM 主机名清单（可选单独订阅） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-MITM-Hosts.conf` |

### 配置步骤

**方式 A · 一键导入懒人配置（推荐）**

1. QX → 右下角「风车」→「配置文件」→ 右上角 `+` →「从 URL 下载」→ 粘贴上面的懒人配置链接：
   - 两份懒人配置均带独立策略组。先备份当前配置，在新配置的 `[server_remote]` 填入节点订阅，再为 `proxy` 选择节点。已有订阅标签可沿用，其他服务组可单独选节点。
2. 想让「秒跳过」生效：设置 → MITM → 开启 → 安装并信任证书（懒人配置均已订阅 `QX-MITM-Hosts.conf` 主机名清单，QX 会自动合并，无需再单独导入主机名）。

**方式 B · 只订阅快照**

1. 风车 →「配置文件」→ 右上角 `+` →「远程资源」→ 类型选「分流规则」→ 填 `QX-Splash-AdBlock.list` → 策略保持 `REJECT` → 保存后长按该资源更新（无需 MITM）。
2. 需要重写再添一条「重写规则」→ 填 `QX-Splash-Rewrite.conf`（主机名已写在文件末尾，QX 会自动合并，不用再手动导入）→ 设置 → MITM → 开启并信任证书。

### 注意

- ⚠️ 导入「整份配置」会**替换你现有的全部配置**（节点、策略组、分流等），导入前先长按现有配置导出备份。只想合并规则：把 `[filter_remote]`、`[rewrite_remote]`、`[mitm]` 三段复制进你自己的 `.conf`。
- **`QX-Lazy-Global.conf` 直接订阅上游原始链接**（hwind 的 Splash-Killer / BlockHttpDNS / AdBlock-Splash、墨鱼 StartUpAds、神机 Advertising、番茄 FanQieNovel、AWAvenue，并附带本仓库的 `QX-MITM-Hosts.conf` MITM 主机名）；上游规则未做本仓库的安全过滤与去重。`QX-Lazy-Global-Local.conf` 则只订阅本仓库合并快照。`[server_remote]` 默认为空，海外分流版请填入你自己的机场订阅，否则海外无节点可用。
- **`QX-Lazy-Global-Local.conf`（海外分流）为三订阅懒人配置**：显式订阅本仓库的**分流（`QX-Splash-AdBlock.list`）+ 重写（`QX-Splash-Rewrite.conf`）+ MITM 主机（`QX-MITM-Hosts.conf`）**三条地址，并在 `[general]` 内置 `resource_parser_url` 资源解析器，不订阅任何第三方上游规则。
- `QX-Lazy-Global.conf` 与 `QX-Lazy-Global-Local.conf` 互相独立，按需择一导入即可。
- 不想解密流量可只用分流（方式 B 第 1 步），或把 `[rewrite_remote]` 各条 `enabled` 改为 `false`。

## 二、Shadowrocket（小火箭）

| 文件 | 用途 |
|---|---|
| `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-Global.conf` | 分组完整版（加密 DNS + 8 个服务策略组 + 去广告重写 + MITM） |
| `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-Lite.conf` | 分组轻量版（加密 DNS + 8 个服务策略组 + 规则拦截，无 MITM） |
| `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-AdBlock.module` | 去开屏模块（仅重写 + `%APPEND%` MITM，适合叠加到已有配置） |
| `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-AdBlock.conf` | 纯去广告完整配置（`FINAL,DIRECT`，不接管代理） |
| `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-AdBlock.list` | 规则集（`IP-CIDR6` 标准语法），用于 `RULE-SET` 远程订阅 |

导入步骤与注意事项见 [shadowrocket/README.md](shadowrocket/README.md)。

## 三、更新机制

- **资源更新**。QX 快照默认每 24 小时检查更新，原版 ConnersHua 分流每 48 小时检查。Shadowrocket 的更新频率取决于客户端设置。
- **仓库快照重建**：`QX-Splash-AdBlock.list` / `QX-Splash-Rewrite.conf` / `QX-MITM-Hosts.conf` 及 Shadowrocket 两件，由 GitHub Actions 每天 04:00（UTC+8）重新合并上游生成并提交。
- 两份懒人配置由同一生成器维护。客户端刷新资源不会替换已导入的策略组或本地规则。
- **脚本镜像**。日常构建不会下载、删除或覆盖脚本。来源不符或缺少镜像会阻止发布。手动运行工作流并勾选 `sync_js` 可生成待审核的 `review-js` 压缩包，该模式不推送。也可在本地运行 `QX_SYNC_JS=1 python3 scripts/build.py`，人工审核脚本差异后再提交。

## 四、懒人配置的独立分流

两份原版配置都保留 `geoip, cn, direct` 和 `final, proxy`。每个服务组都可以指定单独节点，或选择 `proxy` 跟随兜底组。Apple、Games 和 Downloads 还提供直连选项，默认排在首位。

| 策略组 | 典型服务 |
|---|---|
| AI | ChatGPT、Claude、Gemini |
| Apple | Apple、iCloud、App Store |
| Media | YouTube、Netflix、Disney+、Spotify |
| Telegram | Telegram 域名，直接访问 IP 的连接按其他规则处理 |
| Dev | GitHub、Docker、npm、PyPI |
| Games | Steam 社区、Xbox、PlayStation |
| Downloads | Steam 内容、Windows 更新、Google 下载 |
| Overseas | 其他已列出的海外服务 |
| proxy | 未匹配且不属于国内 IP 的流量 |

**旧版升级**。导出备份，使用原地址下载为新配置。迁移节点订阅和本地个性化设置，避免重复定义 `proxy`，再更新资源并选择节点。仅刷新远程规则不会新增策略组。

- `QX-Lazy-Global.conf` 在广告订阅之后、四条 ConnersHua 规则之前加载 [独立服务分流](QX-Lazy-Services.list)。请保留文件内的不同策略。ConnersHua 的两条代理列表交给 Overseas。
- `QX-Lazy-Global-Local.conf` 将服务规则写入 `[filter_local]`，仍只订阅三条快照。服务域名调整后需重新下载配置或同步该段。
- 两版均沿用原有 DNS、广告、重写和 MITM 设置。实际命中可在 QX 请求日志中检查。服务域名由 `scripts/build.py` 的 `service_routes()` 管理，具体子域优先于父域。

---

## 数据来源与致谢

- [hwind2021/QuantumultX-AdBlock-CN](https://github.com/hwind2021/QuantumultX-AdBlock-CN)（Splash-Killer / BlockHttpDNS / AdBlock-Splash / MITM，每日更新）
- [ddgksf2013/ddgksf2013](https://github.com/ddgksf2013/ddgksf2013) · [墨鱼去开屏 2.0 / StartUpAds.conf](https://ddgksf2013.top/rewrite/StartUpAds.conf)（已抓包 400 余应用去开屏）
- 神机 DivineEngine（原仓库已下架，采用镜像 [HengLiu2282/DivineEngine](https://github.com/HengLiu2282/DivineEngine) 的 `Quantumult/*/Guard/Advertising` 系列）
- [Orz-3/QuantumultX · Orz-3.conf](https://github.com/Orz-3/QuantumultX/blob/master/Orz-3.conf)（懒人配置结构参考）
- [ConnersHua/RuleGo](https://github.com/ConnersHua/RuleGo)（国内外分流规则）
- [zqzess/rule_for_quantumultX](https://github.com/zqzess/rule_for_quantumultX)（番茄小说去广告 FanQieNovel.snippet / qxrewrite）
- [TG-Twilight/AWAvenue-Ads-Rule](https://github.com/TG-Twilight/AWAvenue-Ads-Rule)（AWAvenue 秋风广告规则·完整版：广告 + 隐私埋点 + 不受欢迎；GPL-3.0，仅作规则聚合引用，见 [NOTICE.md](NOTICE.md)）
- 上游：[blackmatrix7/ios_rule_script](https://github.com/blackmatrix7/ios_rule_script)

> 墨鱼原项目声明：**本库内容禁止公众号、自媒体进行任何形式的转载或发布**，此处仅作个人使用规则的合并引用。规则数据版权归各上游作者，详见 [NOTICE.md](NOTICE.md) 与 [LICENSE](LICENSE)。

## 免责声明

- 本项目仅供学习交流，规则数据均来自公开开源项目。
- 请在遵守当地法律法规的前提下使用，请勿用于商业或违法用途。
- 广告是许多免费服务的主要收入来源，如认可某 App，建议加入白名单或购买会员支持开发者。
- 使用本规则可能导致部分 App 功能异常，请自行判断风险。
