# dingtalk-send-by-name

按**姓名**直接发钉钉消息的可复用 Skill——服务端搜索 userid → 工作通知/机器人单聊 → 可查真实送达。

一次调用完成全链路，**不遍历部门、不受组织规模影响**（万级部门的集团实测可用）。

## 它解决什么问题

钉钉开放平台的常用接口只有"手机号/userid 精确查 + 部门枚举"——想按姓名找人，传统做法只能把部门成员全拉下来逐个比对，大组织必然超时超限。本 skill 使用官方**服务端搜索接口** `/v1.0/contact/users/search`（权限点 `qyapi_addresslist_search`），一次 HTTP 调用按姓名/拼音/英文名定位人，再直接发送。

## 快速开始

```bash
# 1. 配置凭据（企业内部应用，开发者后台"凭证与基础信息"页获取）
cp .env.example .env   # 填入 AppKey/AppSecret/AgentId（.env 已被 gitignore，不会提交）

# 2. 一条命令：姓名 → 发送（脚本自动读取 .env，无需 export）
python scripts/send_by_name.py --name 张三 --content "服务器 CPU 告警"

# 更多用法
python scripts/send_by_name.py --name 张三 --title 晨报 --markdown --content "# 标题\n正文" --check
python scripts/send_by_name.py --name 张三 --content "私聊" --robot      # 机器人单聊（≤20人）
```

- 退出码：`0` 成功；`1` 错误；`2` 姓名多候选（脚本列出 userid｜姓名｜职位，用 `--user <userid>` 消歧重试）
- 成功末行输出 `USERIDS=...` 纯值，供上游系统引用
- `--check` 查询真实送达：已读/未读/失败/无效名单 + 进度（**超限/同内容重复时发送接口返回"成功"但对方收不到，只有送达查询揭示真相**）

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

**给 AI 智能体用时的凭据**（详见 SKILL.md"凭据"）：

- 脚本自动加载：进程环境变量 → `~/.dingtalk/env` → 技能目录的 `.env`。本机用前者；智能体平台的沙箱
  每次全新、`~/.dingtalk/env` 不保留，把 `.env` 放在技能目录（与 SKILL.md 同级）即可，配置一次长期有效；
- 报错分三类，互不混淆：`凭据未加载`（没找到）、`凭据已加载但被钉钉拒绝`（密钥不对）、
  `无法连接钉钉 API`（沙箱出网被拦，与凭据无关）；
- **隔离的边界**：技能目录的 `.env` 对能读技能文件的模型和人明文可见——自动加载只是让模型"不必读"。
  要让密钥不可达，需由运维在沙箱**之外**运行 `python scripts/serve.py` 凭据网关（只暴露 `POST /send`），
  或改用平台凭据注入；在智能体自己的沙箱里启动网关没有隔离作用。

MIT License。
