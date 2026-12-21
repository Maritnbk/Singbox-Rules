# Singbox-Rules
Automatically compile source to binary rule-set

感谢上游广告规则  [秋风广告规则](https://github.com/TG-Twilight/AWAvenue-Ads-Rule)

## 输出文件

| 规则集 | sing-box | Anywhere |
| --- | --- | --- |
| 秋风广告规则 | `rule/AWAvenue-Ads-Rule-Singbox.srs` | `rule/AWAvenue-Ads-Rule-Anywhere.arrs` |
| 个人直连 | `rule/Personal-Direct.srs` | `rule/Personal-Direct-Anywhere.arrs` |

## Anywhere 使用

Anywhere 使用 `.arrs` 文本规则集，可在应用内导入文件，或添加路径以 `.arrs` 结尾的订阅 URL：

- `https://raw.githubusercontent.com/Maritnbk/Singbox-Rules/main/rule/AWAvenue-Ads-Rule-Anywhere.arrs`
- `https://raw.githubusercontent.com/Maritnbk/Singbox-Rules/main/rule/Personal-Direct-Anywhere.arrs`

导入后请按需要在 Routing 中确认规则集的动作：

- `AWAvenue-Ads-Rule-Anywhere.arrs` 带有 `routing = 2`，首次导入时初始化为 **REJECT**。
- `Personal-Direct-Anywhere.arrs` 带有 `routing = 1`，首次导入时初始化为 **DIRECT**。
- `routing` 只在首次创建规则集时生效，后续订阅刷新不会覆盖本地手动设置的动作。

## 转换说明

`scripts/singbox_to_arrs.py` 将 sing-box source rule-set JSON 转换为 Anywhere `.arrs`：

- `ip_cidr` -> `0`（IPv4 CIDR）或 `1`（IPv6 CIDR）
- `domain_suffix` -> `2`（Domain Suffix；开头的 `.` 会被去掉，因此也会匹配域名本身）
- `domain` -> `2`（Anywhere 没有精确域名类型，转为 Domain Suffix，也会匹配子域名）
- `domain_keyword` -> `3`（Domain Keyword）
- `process_name` -> `4`（Process Name，仅 macOS 生效）
- `domain_regex` 以及其他 Anywhere 不支持的条件会被跳过并输出警告

转换命令示例：

```sh
python3 scripts/singbox_to_arrs.py Personal-Direct.json rule/Personal-Direct-Anywhere.arrs \
  --name "Personal-Direct" --routing direct
```
