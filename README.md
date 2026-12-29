# QX-Splash-AdBlock · 配置方法

一份面向 **Quantumult X** 与 **Shadowrocket** 的开屏广告拦截规则集（聚合 hwind2021 / 墨鱼 / 神机 DivineEngine / 番茄小说 / AWAvenue）。

> 导入前请先导出备份当前配置；导入时请使用下方 **`raw.githubusercontent.com`** 直链，不要直接粘贴 GitHub 网页地址。

## 快速选择

| 需求 | Quantumult X | Shadowrocket |
|---|---|---|
| **本地订阅版**（推荐，订阅本仓库合并快照，已过滤去重，含重写与 MITM） | [QX-Lazy-Global-Local.conf](https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Lazy-Global-Local.conf) | [Shadowrocket-Global.conf](https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-Global.conf) |
| **上游直连版**（直接订阅各上游原始规则，含重写与 MITM） | [QX-Lazy-Global.conf](https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Lazy-Global.conf) | [Shadowrocket-Lite.conf](https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-Lite.conf)（无 MITM） |
| **保留自己的配置**（仅叠加去广告规则） | [纯拦截规则](https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Splash-AdBlock.list) / [重写规则](https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Splash-Rewrite.conf) | [纯拦截规则](https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-AdBlock.list) / [重写模块](https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-AdBlock.module) |

## 规则规模

每日由 GitHub Actions 重建合并快照：共去重分流规则 **1735** 条（HOST 931 / HOST-SUFFIX 705 / HOST-KEYWORD 34 / IP-CIDR 60 / IP6-CIDR 4 / USER-AGENT 1），URL 重写 **676** 条，MITM 主机 **481** 个。

规则来源与许可见 [NOTICE.md](NOTICE.md)，版本更新记录见 [CHANGELOG.md](CHANGELOG.md)，实机检查见 [客户端验收清单](VERIFY.md)。

## 一、Quantumult X

### 1. 完整配置（导入为新配置）

| 版本 | 说明 | Raw 导入地址 |
|---|---|---|
| **本地订阅版**（推荐） | 仅订阅本仓库合并快照（分流 + 重写 + MITM 主机），已安全过滤与去重，不依赖第三方上游 | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Lazy-Global-Local.conf` |
| **上游直连版** | 直接订阅 hwind / 墨鱼 / 神机 / 番茄 / AWAvenue / ConnersHua 原始规则，附带本仓库服务分流与 MITM 主机 | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Lazy-Global.conf` |

**导入步骤**
1. 先导出当前配置备份。在 QX 右下角「风车」→「配置文件」→ 右上角 `+` →「从 URL 下载」，填入上方链接并保存为新配置。
2. 切换前在本机编辑 `[server_remote]`，去掉示例行开头的 `#`，填入自己的 QX 节点订阅地址（已有订阅标签可沿用；请勿把含订阅密钥的配置提交到公开仓库）。
3. 更新节点与远程规则资源，在策略组中选择节点后启用。
4. 如需 HTTPS 开屏「秒跳过」：设置 → MITM → 开启 → 生成并信任证书（两份配置均已内置订阅 `QX-MITM-Hosts.conf`，QX 会自动合并，无需再单独导入主机名）。不想解密流量可关闭 `[rewrite_remote]` 里的重写订阅。

> **两版区别**
> - **本地订阅版（`QX-Lazy-Global-Local.conf`）**：只订阅本仓库的 `QX-Splash-AdBlock.list`、`QX-Splash-Rewrite.conf`、`QX-MITM-Hosts.conf` 三份合并快照，分流规则内联在 `[filter_local]` 中，稳定性更高且经过安全过滤。
> - **上游直连版（`QX-Lazy-Global.conf`）**：直接拉取各上游原始地址，并在广告与 ConnersHua 规则之间加载 [QX-Lazy-Services.list](QX-Lazy-Services.list)（ConnersHua 两条代理列表交给 `Overseas`）；原始上游规则不经过本仓库快照的安全过滤与去重。

### 2. 仅订阅快照（保留自有配置）

| 用途 | Raw 订阅地址 |
|---|---|
| 分流规则快照（无需 MITM） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Splash-AdBlock.list` |
| 重写规则快照（需 MITM，末尾自带主机名） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-Splash-Rewrite.conf` |
| MITM 主机名清单（可选单独订阅） | `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/QX-MITM-Hosts.conf` |

1. 风车 →「配置文件」→ 右上角 `+` →「远程资源」→ 类型选「分流规则」→ 填入 `QX-Splash-AdBlock.list`，策略保持 `REJECT`，保存后更新（无需 MITM）。
2. 如需去开屏重写，再添一条「重写规则」→ 填入 `QX-Splash-Rewrite.conf`（主机名已在文件末尾，QX 会自动合并），并在设置中开启 MITM 且信任证书。

## 二、Shadowrocket（小火箭）

| 文件 | 用途 |
|---|---|
| `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-Global.conf` | 分组完整版（海外 / 直连 / AI 分流 + 地区组 + 加密 DNS + `RULE-SET` 去广告 + 原生重写 + MITM，`FINAL,Gateway`） |
| `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-Lite.conf` | 分组轻量版（海外 / 直连 / AI 分流 + 地区组 + 加密 DNS + `RULE-SET` 去广告，无重写与 MITM） |
| `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-AdBlock.module` | 去开屏模块（仅重写 + `%APPEND%` MITM，适合叠加到已有配置） |
| `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-AdBlock.conf` | 纯去广告完整配置（`FINAL,DIRECT`，不接管代理） |
| `https://raw.githubusercontent.com/peach240151/qx-splash-rules/main/shadowrocket/Shadowrocket-AdBlock.list` | 纯规则集（`IP-CIDR6` 标准语法），用于 `RULE-SET` 远程订阅 |

详细导入步骤与注意事项见 [shadowrocket/README.md](shadowrocket/README.md)。

## 三、分流策略与地区组

分流精简为 **海外、直连、AI** 三类，并保留 **地区组** 与自动测速/故障切换组：

| 分流类型 | 策略组 | 覆盖范围 |
|---|---|---|
| **AI** | `AI` | ChatGPT / OpenAI、Claude / Anthropic、Gemini / AI Studio、HuggingFace |
| **海外** | `Overseas`（及兜底 `proxy` / `Gateway`） | Google、YouTube、Meta、X、Telegram、GitHub、流媒体、社区及其他海外服务 |
| **直连** | `direct` / `DIRECT` | 国内常用域名、`.cn`、Apple / Microsoft / Steam 下载、局域网与 `geoip, cn` |

**地区组与选节点**
- 内置四个地区组：**`HongKong`**（香港）、**`Japan`**（日本）、**`Singapore`**（新加坡）、**`USA`**（美国），按节点名称自动筛选；无匹配时可改用对应手选组（`AINodes` / `OverseasNodes` / `Nodes` / `Manual`）。
- 例如让 AI 走美国节点、其他海外流量走香港或日本节点：将 `AI` 选为 `USA`（或 `AINodes` 内单选）、将 `Overseas` 选为 `HongKong` / `Japan`（或 `OverseasNodes` 内单选）。
- `Failover` 按可用性自动切换，`Fastest` 按延迟测速选节点（默认间隔 600 秒、容差 50 毫秒）。
- **DNS**：QX 配置默认使用阿里 DoH，`.cn` 子域使用腾讯 DoH，局域网后缀交给系统解析；Shadowrocket 分组版启用 IPv6 但不优先，DoH 故障时可能回退到明文 DNS。
- **旧版升级**：请下载为新配置并迁移节点订阅与本地设置，仅刷新远程规则不会更新策略组结构。

## 四、更新机制与维护

- **自动重建**：GitHub Actions 每天 04:00（UTC+8）重新拉取上游并更新本仓库的合并快照与配置文件；QX 快照默认每 24 小时检查更新，ConnersHua 分流每 48 小时检查更新。
- **误拦白名单**：维护者可在 [allowlist.txt](allowlist.txt) 每行填写一个域名后重建，仅移除同名 `HOST` 与 `HOST-SUFFIX` 广告规则（后者同时影响子域）；若父域或关键词仍会拦截，构建会中止并提示。此机制仅作用于仓库合并快照，不修改第三方原始订阅或重写。
- **更新保护**：每个上游都需通过解析条数检查；分流、重写、MITM 任一类别较上次快照丢失超过 15% 时停止发布，线上保持上一成功版本。
- **脚本镜像**：日常构建不自动下载、删除或覆盖 `scripts/js/`；需更新脚本镜像时，手动触发工作流并勾选 `sync_js`（仅导出待审核压缩包，不自动推送），或在本地运行 `QX_SYNC_JS=1 python3 scripts/build.py` 审核后再提交。
- **本地验证**：修改代码或规则后，依次运行：
  ```bash
  python3 scripts/build.py
  python3 scripts/validate.py
  python3 -m unittest discover -s tests
  ```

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
