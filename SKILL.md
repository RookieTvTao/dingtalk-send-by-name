---
name: dingtalk-send-by-name
description: 按姓名直接发钉钉消息（企业应用 API）：姓名/拼音服务端搜索 userid → 工作通知或机器人单聊 → 可查真实送达。零第三方依赖，也可在 Dify/n8n/Coze 等任意平台复用同一配方。
metadata:
  category: messaging
  requires:
    env:
      - DINGTALK_APP_KEY
      - DINGTALK_APP_SECRET
---

# 按姓名发钉钉消息（企业应用 API）

服务端搜索接口 `/v1.0/contact/users/search`（权限点 `qyapi_addresslist_search`，企业内部应用可用）
让"姓名→userid→发消息"一次成型，**不遍历部门、不受组织规模影响**。本 skill 把这条链路封装成
单个脚本 + 任意平台可复用的 HTTP 配方。

## 凭据与隔离（重要：密钥永不出现在对话里）

**铁律：凭据缺失时，引导用户自己执行下面的配置命令或编辑文件；禁止让用户把 AppKey/AppSecret
粘贴到对话中。** 模型只需调用脚本，不需要（也不应该）知道密钥值。

三级方案按隔离强度递增：

1. **凭据文件（推荐日常用）**：写入 `~/.dingtalk/env`（KEY=VALUE 行，格式同 `.env.example`）。
   脚本启动时自动加载（进程环境变量优先）。配置一次永久生效，任何会话/智能体无需再提供。
2. **系统环境变量**：`setx DINGTALK_APP_KEY xxx` 等（Windows，重开终端生效）；或写入 shell profile。
   效果同上，适合整机统一管理。
3. **本地凭据网关（真隔离，适合把能力开放给不受信任的智能体）**：
   `python scripts/serve.py`（仅监听 127.0.0.1，默认 8931）。密钥锁在网关进程内，
   模型只能 HTTP 调用发送、**任何途径都取不到密钥本体**：
   ```bash
   curl -s http://127.0.0.1:8931/send -H "Content-Type: application/json; charset=utf-8" \
        -d '{"name":"张三","content":"内容"}'      # 支持 user/markdown/title/robot/check 同 CLI
   # 响应：200 成功（userids/task_id）；409 多候选（带 candidates，改传 user 重试）；4xx 错误
   ```
   注意：内联中文 JSON 在部分 shell（Git Bash）会编码损坏，务必用 `--data-binary @文件` 或
   平台原生 JSON 体。

威胁模型说明：方案 1/2 中密钥位于模型可执行命令的环境里——模型不会主动看到它，但**理论上**
能执行 `env` 类命令读到；需要绝对隔离（密钥物理上不可达）就用方案 3 网关，或把发送环节放到
Dify 插件（凭据平台加密存储，Agent 只见工具输出）。

## 凭据（环境变量，一次配置）

凭据**只进环境变量/`.env`（已被 .gitignore 排除），绝不写进代码、文档或提交仓库**。

```
DINGTALK_APP_KEY     企业内部应用 AppKey
DINGTALK_APP_SECRET  AppSecret
DINGTALK_AGENT_ID    工作通知必填（应用详情页）
DINGTALK_ROBOT_CODE  仅 --robot 模式：应用所配机器人的 AppKey
```

应用侧前置（管理员一次性）：开通「搜索企业通讯录 qyapi_addresslist_search」；工作通知还需
「通讯录部门成员读权限」用于消歧时补姓名（可选）；发布可用范围需覆盖接收人。

## 命令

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
- 不输出/不落盘 token 与 AppSecret。

## 边界与坑（来自 2 万部门集团实测）

- 关键词只匹配**姓名/拼音/英文名**，**不支持工号**；模糊匹配可能多候选，自动化流程必须处理退出码 2。
- 搜索范围=应用**通讯录权限范围**：范围外的人搜不到、也**发不到**（发送同样校验）。
- 工作通知 100 人/次、机器人 20 人/次；**同人同内容一天只送达一条**；超限时接口返回
  "成功"但对方收不到——`--check` 或 getsendresult 才见真相。
- 1 万+ 部门的组织**不要**尝试部门遍历类方案，本链路（服务端搜索）正是为此而生。

## 接入其他平台

全部能力就是 3 个 REST 端点 + 1 个 token 端点，任何能发 HTTP 的平台（n8n / Coze / iFlow /
脚本 / 低代码）都能接：配方与 curl 示例见 [references/other-platforms.md](references/other-platforms.md)。
Dify 用户可直接装市场插件 `rookietvtao/dingtalk-direct`（同一链路的节点化封装）。
