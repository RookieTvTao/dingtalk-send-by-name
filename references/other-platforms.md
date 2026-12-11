# 任意平台接入配方（HTTP 原生）

四个请求按序调用即可。所有 POST 体必须是 **UTF-8 JSON**；中文经 shell 内联易乱码，
建议平台原生 JSON 体或文件体。

## 1. 取 accessToken（有效期 7200s，缓存复用）

```
POST https://api.dingtalk.com/v1.0/oauth2/accessToken
{"appKey":"...", "appSecret":"..."}
→ {"accessToken":"...", "expireIn":7200}
```

## 2. 按姓名搜 userid（一次调用，免遍历）

```
POST https://api.dingtalk.com/v1.0/contact/users/search
Header: x-acs-dingtalk-access-token: <token>
{"queryWord":"张三","offset":0,"size":20}          # 加 "fullMatchField":1 为精确匹配
→ {"hasMore":false,"totalCount":1,"list":["manager123"]}   # list 是纯 userid 字符串数组
```

权限点 `qyapi_addresslist_search`；只匹配姓名/拼音/英文名，**不匹配工号**；
范围=应用通讯录权限范围。

## 3. 发工作通知（100 人/次）

```
POST https://oapi.dingtalk.com/topapi/message/corpconversation/asyncsend_v2?access_token=<token>
{"agent_id":123,"userid_list":"manager123","to_all_user":false,
 "msg":{"msgtype":"text","text":{"content":"内容"}}}
→ {"errcode":0,"task_id":3445...}
```

markdown：`"msg":{"msgtype":"markdown","markdown":{"title":"标题","text":"# md…"}}`（≤2048 字节）。
机器人单聊替代方案（20 人/次，Header 同第 2 步）：
`POST /v1.0/robot/oToMessages/batchSend`，body
`{"robotCode":"机器人AppKey","userIds":["manager123"],"msgKey":"sampleText","msgParam":"{\"content\":\"内容\"}"}`。

## 4. 查真实送达（工作通知，可选但推荐）

```
POST https://oapi.dingtalk.com/topapi/message/corpconversation/getsendresult?access_token=<token>
{"agent_id":123,"task_id":3445...}
→ {"errcode":0,"send_result":{"invalid_user_id_list":[],"failed_user_id_list":[],"forbidden_list":[],"read_user_id_list":[...],"unread_user_id_list":[...]}}
```

逐人状态在响应**顶层**的 `send_result`（不在 `result` 里），发送后立刻可查；进度百分比是另一个接口
`getsendprogress`，同样在顶层 `progress`，会滞后几秒。`invalid_user_id_list` 点名未送达账号。
**注意：超限/同内容重复时第 3 步仍返回成功，只有本接口揭示真相**（同人同内容一天只送达一条；
每人每天 500 条/应用）。结果只保留一段时间，隔久了再查返回 `errcode 40035`。

## 平台要点

- **n8n / Coze / iFlow / 任意低代码**：HTTP Request 节点 ×4，token 存变量并按 expireIn
  提前 5 分钟刷新；中文务必走 JSON body 字段而非字符串拼接。
- **curl**：`--data-binary @body.json` + `Content-Type: application/json; charset=utf-8`。
- **Dify**：市场直装 `rookietvtao/dingtalk-direct`（同链路已节点化：搜索/发送/查送达/变量直连）。
- 错误速查：`errcode 88 / subcode 60011`=权限点未开；`50004`=通讯录权限范围不含目标；
  `staffId.notExisted`=userid 无效（常见于把工号/姓名当 userid 传）。
