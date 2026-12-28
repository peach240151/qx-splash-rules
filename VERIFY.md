# 客户端验收清单

本清单用于记录真实设备结果。自动化检查仅验证项目约束，不表示客户端已通过验收。

1. 记录应用版本、系统版本、提交号和文件名。备份原配置，用新文件导入，保留旧配置。若提示语法错误，记录原文、行号和附近两行，隐藏订阅密钥。
2. QX 分别检查懒人海外分流版（`QX-Lazy-Global.conf`）和 Lite（`QX-Lite.conf`），Lite 的节点订阅标签使用 Airport。小火箭检查 Global、Lite，确认 Gateway 跟随首页当前节点。纯去广告版应保持 FINAL,DIRECT。
3. 先检查节点列表和规则是否已更新。AI 选择 AINodes，Media 选择 MediaNodes，分别指定不同节点。在请求日志中确认 api.openai.com 和 www.youtube.com 的策略。修改其中一个节点，另一个应保持不变。
4. 检查 gemini.google.com、dl.google.com 和 www.google.com 分别匹配 AI、Downloads 和 Overseas。确认国内网站和局域网设备可直连。双栈网络检查 IPv4 和 IPv6。检查地区空组是否可切回手选。
5. 使用测试节点确认 Failover 在首节点不可用时切换，Fastest 能返回测速结果。记录空组或失败的客户端版本。
6. 检查已知广告域名命中拒绝，正常登录和支付不应被解密。Lite 无需证书。测试 HTTPS 重写仅使用已授权的测试证书和设备。检查普通网页不会仅因路径包含 splash 而被拒绝。
7. 关闭测试配置，恢复备份。报告中不要提供证书私钥、完整订阅 URL 或请求正文。
