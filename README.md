# dingtalk-send-by-name

按**姓名**直接发钉钉消息的可复用 Skill——服务端搜索 userid → 工作通知/机器人单聊 → 可查真实送达。

一次调用完成全链路，**不遍历部门、不受组织规模影响**（万级部门的集团实测可用）。

## 它解决什么问题

钉钉开放平台的常用接口只有"手机号/userid 精确查 + 部门枚举"——想按姓名找人，传统做法只能把部门成员全拉下来逐个比对，大组织必然超时超限。本 skill 使用官方**服务端搜索接口** `/v1.0/contact/users/search`（权限点 `qyapi_addresslist_search`），一次 HTTP 调用按姓名/拼音/英文名定位人，再直接发送。

## 快速开始

```bash
# 1. 配置凭据（企业内部应用，开发者后台"凭证与基础信息"页获取）
cp .env.example .env   # 填入 AppKey/AppSecret/AgentId（.env 已被 gitignore，不会提交）

# 2. 一条命令：姓名 → 发送
export $(grep -v '^#' .env | xargs) && \
python scripts/send_by_name.py --name 张三 --content "服务器 CPU 告警"

# 更多用法
python scripts/send_by_name.py --name 张三 --title 晨报 --markdown --content "# 标题\n正文" --check
python scripts/send_by_name.py --name 张三 --content "私聊" --robot      # 机器人单聊（≤20人）
```

- 退出码：`0` 成功；`1` 错误；`2` 姓名多候选（脚本列出 userid｜姓名｜职位，用 `--user <userid>` 消歧重试）
- 成功末行输出 `USERIDS=...` 纯值，供上游系统引用
- `--check` 会在发送 3 秒后查询真实送达（**超限/同内容重复时发送接口返回"成功"但对方收不到，只有送达查询揭示真相**）

## 前置条件（管理员一次性配置）

1. 钉钉开发者后台创建**企业内部应用**，记录 AppKey/AppSecret/AgentId
2. 权限管理开通「搜索企业通讯录」（`qyapi_addresslist_search`，无需审批）
3. **通讯录权限范围**与**发布可用范围**覆盖目标接收人（范围外搜不到也发不到）

## 接入其他平台

全部能力 = 4 个 REST 端点（token → 搜索 → 发送 → 查送达），n8n / Coze / iFlow / 任意低代码或脚本平台均可直接接：见 [references/other-platforms.md](references/other-platforms.md)。

Dify 用户可直装市场插件 [`rookietvtao/dingtalk-direct`](https://marketplace.dify.ai/plugin/rookietvtao/dingtalk-direct)（同一链路的节点化封装，9 个工具）。

## 已知边界（来自 2 万部门集团实测）

- 关键词只匹配**姓名/拼音/英文名**，不支持工号
- 搜索结果受应用通讯录权限范围约束；模糊匹配可能多候选，自动化流程必须处理退出码 `2`
- 工作通知 100 人/次、机器人单聊 20 人/次、同人同内容一天一条、每人 500 条/天

## 安全

凭据只进环境变量/`.env`，绝不入库（`.gitignore` 已排除，示例文件全占位）。脚本不输出、不落盘 token 与 AppSecret。

**给 AI 智能体用时的凭据隔离**（详见 SKILL.md"凭据与隔离"）：

- 日常：写入 `~/.dingtalk/env`，脚本自动加载——密钥永不出现在对话里，配置一次长期有效；
- 强隔离：`python scripts/serve.py` 启动本地凭据网关（仅 127.0.0.1），智能体只能 HTTP 调用
  `POST /send` 发消息，**任何途径取不到密钥本体**——适合把能力开放给不受信任的智能体环境。

MIT License。
