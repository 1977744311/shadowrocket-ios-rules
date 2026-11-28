# Shadowrocket iOS 日用规则

面向中国大陆网络。常见国内 App、苹果推送、局域网和公共 Wi-Fi 登录尽量走本地通道。境外和未分类域名使用 Shadowrocket 首页选中的节点，广告按域名拦截。

## 导入到 iPhone

1. 在 Shadowrocket 打开「配置 → 右上角 +」，粘贴订阅地址并下载。之前通过本地文件导入的用户也从此地址导入一次。[公开订阅地址](https://raw.githubusercontent.com/1977744311/shadowrocket-ios-rules/refs/heads/main/shadowrocket-ios.conf)
2. 点击新配置并选择「使用配置」。回到首页，将「全局路由」设为「配置」，选中原来能用的节点，再重新连接。切回原配置即可恢复。[Shadowrocket 配置导入说明](https://github.com/LOWERTOP/Shadowrocket/wiki#配置文件)
3. 在「设置 → 自动更新 → 配置」开启「自动后台更新」，间隔设为 1 天，并在 iOS「设置 → 通用 → 后台 App 刷新」允许 Shadowrocket 刷新。也可以在配置页手动点「更新配置」。[Shadowrocket 自动更新说明](https://github.com/LOWERTOP/Shadowrocket/wiki#自动更新)

## 两个上游实际差异

- Johnshall 的「国内外划分 + 广告」在广告规则之前混有代理 `IP-CIDR`，广告中也有 IP 段，最后有裸 `GEOIP,CN,DIRECT`。在地址未知时，这些规则可能要求客户端先解析域名才知道走哪条路。2026-11-28 抽样的构建内有 17 条代理 CIDR、128 条拦截 CIDR 和 1 条 GEOIP，均无 `no-resolve`。[Johnshall 实际发布文件](https://johnshall.github.io/Shadowrocket-ADBlock-Rules-Forever/sr_cnip_ad.conf) · [Shadowrocket 匹配说明](https://github.com/LOWERTOP/Shadowrocket/wiki#no-resolve的作用)
- NZNL31 把自身生成的主要列表改成域名列表，禁了系统 DNS 回退，保留末尾 `GEOIP` 的 `no-resolve`。主配置仍直接引用多份第三方规则，抽查的 `ProxyGFWlist`、`BanProgramAD` 和 `LocalAreaNetwork` 中有 IP 规则，抽查到的 IP 条目已有 `no-resolve`。两套上游当前发布的配置都关闭 IPv6。[NZNL31 实际发布文件](https://nznl31.github.io/Shadowrocket-Ad-DNS-Leak-Rules/a-nomad.conf) · [ACL4SSR 局域网列表](https://github.com/ACL4SSR/ACL4SSR/blob/master/Clash/LocalAreaNetwork.list)
- 去掉主动解析后，单靠 GEOIP 无法替未解析的国内域名决定直连。新版补入 V2Fly 的 `geolocation-cn`，将域名广告拦截放在国内通用直连之前。移除两个 Amazon/AWS 泛关键词，AWS 中国区域使用的 `amazonaws.com.cn` 可直接匹配国内规则。[V2Fly 国内域名数据](https://github.com/v2fly/domain-list-community/blob/master/data/geolocation-cn) · [AWS 中国区域端点](https://docs.amazonaws.cn/en_us/aws/latest/userguide/endpoints-Beijing.html)
- NZNL31 的一个 DoH 入口 `1.12.12.12` 在本机探测时应答正常，DNSPod 已公告停止公开提供这一 IP 接入方式。新版主 DNS 用两个阿里 DoH IP，备用为通过所选节点访问的 Cloudflare DoH。两类公网 DNS 都使用 HTTPS，通用回退禁用系统 DNS。阿里主入口均不可达且节点无法启动时，公网查询可能失败。[DNSPod IP 接入公告](https://docs.dnspod.cn/notices/mian-fei-ban-dot-dohbu-zai-gong-kai-ipjie-ru-de-gong-gao/) · [Cloudflare DoH 文档](https://developers.cloudflare.com/1.1.1.1/encryption/dns-over-https/make-api-requests/)

## DNS 与 iOS 兼容性

- 配置先匹配域名，末尾的 IPv4、IPv6 和 GeoIP 规则全部加 `no-resolve`。代理域名按 Shadowrocket 的远端解析行为处理。常见硬编码公共 DNS 的 53 端口查询由配置接管。
- 公共 Wi-Fi 登录检查和常见私网后缀保留本地解析，其他明确直连的公网域名优先用国内 DoH。保留 IPv6，优先 IPv4。应用自己的加密 DNS、iCloud 专用代理及系统绕过流量的行为要按真机日志和网络侧数据核实。[Apple 公共 Wi-Fi 登录说明](https://support.apple.com/en-us/102554) · [Apple IPv6-only 网络说明](https://developer.apple.com/support/ipv6/) · [Shadowrocket 版本记录](https://apps.apple.com/us/app/shadowrocket/id932747118)
- 如果某个 App 特定功能仍出问题，在同一网络和节点下查 Shadowrocket 请求日志里的目标域名、命中规则和策略。登录或支付被广告规则拦下时，可以在 `profile.conf.in` 的本地例外段加精确 `DOMAIN,域名,DIRECT`。公共 Wi-Fi 的登录页如果由网络重定向且仍打不开，先暂停隧道完成登录，再重新连接。

## 每日构建

GitHub Actions 在默认分支安排每天北京时间 **09:37** 构建，并支持手动运行。它先跑回归测试，再下载和校验上游，收到有效的新内容时提交 `shadowrocket-ios.conf`。生成的配置设置了 `update-url`，手机会从同一地址获取新版，后台更新时间由 iOS 调度。遇到下载或校验失败时，订阅继续提供上次成功构建的版本。[GitHub Actions 定时触发规则](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

本地构建需要 Python 3.10 或更新版本。读取固定快照时，可以通过 `--johnshall` 和 `--china` 传入本地文件。

```bash
python3 -m unittest -v
python3 build_rules.py
```

## 真机验收

同一节点下，用家里 Wi-Fi、蜂窝网络、曾出问题的 Wi-Fi 各测一次。

| 检查 | 预期 |
| --- | --- |
| 连上需要认证的 Wi-Fi | iOS 能弹出登录界面并完成认证 |
| 打开局域网设备或 `.local` 服务 | 能访问，局域网地址没有走代理 |
| 打开先前异常的 App，操作一次出过问题的功能 | 能完成该操作，并在请求日志看到对应的分流策略 |
| 打开一个境外网站和一个 DNS 泄漏检测页 | 连接命中 `PROXY`，再核对检测页的解析器归属。检测页只覆盖自己触发的 DNS 查询 |

进一步确认代理域名的 DNS 路径时，可以在自己管理的 Wi-Fi 网关观察该 iPhone 有没有把一次性测试域名送到本地或运营商的 53 端口。将系统或浏览器的专用代理状态记在同一份测试记录中。配置使用 IP 形式的 DoH，iOS 在 IPv6-only 网络中的 NAT64 路径需要另测。

## 数据来源和许可

规则改编自 Moshel 和 Johnshall 的项目，按 CC BY-SA 4.0 分发。国内域名来自 V2Fly 的 MIT 数据，完整 MIT 署名及许可置于配置末尾。域名优先和下载后校验的做法参考 NZNL31。[Johnshall 许可](https://github.com/Johnshall/Shadowrocket-ADBlock-Rules-Forever/blob/release/LICENSE) · [V2Fly 许可](https://github.com/v2fly/domain-list-community/blob/master/LICENSE) · [NZNL31](https://github.com/NZNL31/Shadowrocket-Ad-DNS-Leak-Rules)
