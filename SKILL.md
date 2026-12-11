---
name: dingtalk-send-by-name
description: 按姓名直接发钉钉消息（企业应用 API）：姓名/拼音服务端搜索 userid → 工作通知或机器人单聊 → 可查真实送达。零第三方依赖，也可在 Dify/n8n/Coze 等任意平台复用同一配方。
metadata:
  category: messaging
---

# 按姓名发钉钉消息（企业应用 API）

服务端搜索接口 `/v1.0/contact/users/search`（权限点 `qyapi_addresslist_search`，企业内部应用可用）
让"姓名→userid→发消息"一次成型，**不遍历部门、不受组织规模影响**。本 skill 把这条链路封装成
单个脚本 + 任意平台可复用的 HTTP 配方。

## 怎么运行

直接运行脚本即可——**不需要先 export 变量，也不要读取或回显任何凭据文件**：

```bash
# 最常用：姓名发工作通知
python scripts/send_by_name.py --name 张三 --content "服务器 CPU 告警"

# markdown / 精确匹配 / 发后查真实送达
python scripts/send_by_name.py --name 张三 --title 晨报 --markdown --content "# 晨报\n要点…" --exact --check

# 机器人单聊私发（≤20 人）
python scripts/send_by_name.py --name 张三 --content "hi" --robot
```

- 退出码：`0` 成功；`1` 错误（信息在首行）；`2` **多候选**——脚本已列出
  `userid｜姓名｜职位`，确认后用 `--user <userid>` 重试。
- 成功末行输出 `USERIDS=...`（纯逗号分隔 userid），供上游系统直接引用。
- `--check` 输出 `送达结果：{"progress": {...}, "send_result": {...}}`：`read/unread_user_id_list`
  是已送达（已读/未读），`failed/invalid/forbidden` 是未送达；`progress_in_percent` 会滞后几秒。

## 凭据（脚本自动加载）

按键逐个查找，先到先得：进程环境变量 → `~/.dingtalk/env` → 技能目录的 `.env`（与本文件同级；
平铺安装时与脚本同目录）。文件为 `KEY=VALUE` 行，可带 `export`、引号、注释。

```
DINGTALK_APP_KEY     企业内部应用 AppKey
DINGTALK_APP_SECRET  AppSecret
DINGTALK_AGENT_ID    工作通知必填（应用详情页）
DINGTALK_ROBOT_CODE  仅 --robot 模式：应用所配机器人的 AppKey
```

应用侧前置（管理员一次性）：开通「搜索企业通讯录 qyapi_addresslist_search」；工作通知还需
「通讯录部门成员读权限」用于消歧时补姓名（可选）；发布可用范围需覆盖接收人。

**铁律：禁止让用户把 AppKey/AppSecret 粘贴到对话里，也不要 cat/echo 凭据文件。** 脚本报错时
按下表处理，配置类错误重试无效：

| 脚本输出 | 含义 | 处理 |
|---|---|---|
| `凭据未加载` | 三处都没找到密钥 | 请管理员把密钥写入上面任一文件。智能体平台的沙箱每次全新，`~/.dingtalk/env` 不保留，用技能目录的 `.env` |
| `凭据已加载但被钉钉拒绝` | AppKey/AppSecret 不对 | 请管理员核对，不要自行改写 |
| `无法连接钉钉 API（网络层失败）` | 出网被拦或不可达，与凭据无关 | 沙箱/主机需放行 `api.dingtalk.com`、`oapi.dingtalk.com`；经代理出网时确认运行脚本的进程环境带 `HTTPS_PROXY` |
| `HTTP 403` / `Forbidden` | 应用缺对应权限点 | 开通信里点名的权限 |

### 关于隔离

同机、同沙箱内，脚本能读到的密钥模型也能读到——自动加载只是让模型"不必读"，不是"读不到"。
随技能包分发的 `.env` 对所有能读技能文件的模型和人**明文可见**。要让密钥对模型不可达，必须把它
放到沙箱之外：由运维在沙箱外运行 `scripts/serve.py`（只暴露 `POST /send` 的凭据网关），或改用
平台凭据存储/环境注入。**不要在智能体自己的沙箱里启动网关**——同沙箱内没有隔离作用。

## 边界与坑（来自 2 万部门集团实测）

- 关键词只匹配**姓名/拼音/英文名**，**不支持工号**；模糊匹配可能多候选，自动化流程必须处理退出码 2。
- 搜索范围=应用**通讯录权限范围**：范围外的人搜不到、也**发不到**（发送同样校验）。
- 工作通知 100 人/次、机器人 20 人/次；**同人同内容一天只送达一条**；超限时接口返回
  "成功"但对方收不到——`--check` 或 getsendresult 才见真相。
- 送达结果只保留一段时间，隔久了再查会返回 `errcode 40035`。
- 1 万+ 部门的组织**不要**尝试部门遍历类方案，本链路（服务端搜索）正是为此而生。

## 接入其他平台

全部能力就是 3 个 REST 端点 + 1 个 token 端点，任何能发 HTTP 的平台（n8n / Coze / iFlow /
脚本 / 低代码）都能接：配方与 curl 示例见 [references/other-platforms.md](references/other-platforms.md)。
Dify 用户可直接装市场插件 `rookietvtao/dingtalk-direct`（同一链路的节点化封装）。
