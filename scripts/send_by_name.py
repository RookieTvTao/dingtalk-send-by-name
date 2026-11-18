# -*- coding: utf-8 -*-
"""按姓名发钉钉消息（企业应用 API，零第三方依赖，Python 3.8+）。

流程：accessToken -> /v1.0/contact/users/search 按姓名搜 userid -> 发工作通知
（或 --robot 机器人单聊）-> 可选 --check 查询真实送达。

环境变量：
  DINGTALK_APP_KEY    必填
  DINGTALK_APP_SECRET 必填
  DINGTALK_AGENT_ID   工作通知必填（默认模式）
  DINGTALK_ROBOT_CODE --robot 模式必填（应用所配机器人的 AppKey）

用法：
  python send_by_name.py --name 张三 --content "你好"
  python send_by_name.py --name 张三 --title 晨报 --markdown --content "# 标题\n正文"
  python send_by_name.py --name 张三 --content "私聊内容" --robot
  python send_by_name.py --user manager123 --content "已知道 userid 时" --check

退出码：0 成功；1 错误；2 搜索多候选需人工消歧（加 --user <userid> 重试）。
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request

API = "https://api.dingtalk.com"
OAPI = "https://oapi.dingtalk.com"
TIMEOUT = 15

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _load_creds_file():
    """Auto-load ~/.dingtalk/env (KEY=VALUE lines) for vars not already in the
    environment, so credentials persist without touching shell profiles and never
    need to be pasted into conversations. Process env always wins."""
    path = os.path.expanduser("~/.dingtalk/env")
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())
    except OSError:
        pass


def _post(url, payload, headers=None):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json; charset=utf-8")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fail(msg, code=1):
    print("ERROR: " + msg)
    sys.exit(code)


def get_token():
    data = _post(API + "/v1.0/oauth2/accessToken", {
        "appKey": os.environ.get("DINGTALK_APP_KEY", ""),
        "appSecret": os.environ.get("DINGTALK_APP_SECRET", ""),
    })
    token = data.get("accessToken")
    if not token:
        fail("获取 accessToken 失败：" + json.dumps(data, ensure_ascii=False)[:300])
    return token


def search_userids(token, word, exact):
    payload = {"queryWord": word, "offset": 0, "size": 20}
    if exact:
        payload["fullMatchField"] = 1
    req = urllib.request.Request(API + "/v1.0/contact/users/search", method="POST")
    req.add_header("Content-Type", "application/json; charset=utf-8")
    req.add_header("x-acs-dingtalk-access-token", token)
    with urllib.request.urlopen(req, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), timeout=TIMEOUT) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("list") or [], data.get("totalCount"), data.get("hasMore")


def user_names(token, userids, limit=10):
    """多候选时补姓名/职位辅助人工消歧；失败则回退原始 userid。"""
    out = {}
    for uid in userids[:limit]:
        try:
            url = OAPI + "/topapi/v2/user/get?" + urllib.parse.urlencode(
                {"access_token": token})
            data = _post(url, {"userid": uid, "language": "zh_CN"})
            r = data.get("result") or {}
            out[uid] = "{}｜{}".format(r.get("name") or "?", r.get("title") or "")
        except Exception:
            out[uid] = "(详情拉取失败，可能缺 qyapi_get_member 权限)"
    return out


def send_work_notice(token, agent_id, userids, content, markdown, title):
    if markdown:
        first = next((ln.strip() for ln in content.splitlines() if ln.strip()), "通知")
        msg = {"msgtype": "markdown",
               "markdown": {"title": title or first.lstrip("#* ").strip(), "text": content}}
    else:
        msg = {"msgtype": "text", "text": {"content": content}}
    url = OAPI + "/topapi/message/corpconversation/asyncsend_v2?" + urllib.parse.urlencode(
        {"access_token": token})
    data = _post(url, {"agent_id": int(agent_id), "userid_list": ",".join(userids),
                       "to_all_user": False, "msg": msg})
    return data.get("task_id")


def send_robot_dm(token, robot_code, userids, content, markdown, title):
    if markdown:
        first = next((ln.strip() for ln in content.splitlines() if ln.strip()), "通知")
        msg_key, param = "sampleMarkdown", {"title": title or first.lstrip("#* ").strip(), "text": content}
    else:
        msg_key, param = "sampleText", {"content": content}
    data = _post(API + "/v1.0/robot/oToMessages/batchSend",
                 {"robotCode": robot_code, "userIds": userids, "msgKey": msg_key,
                  "msgParam": json.dumps(param, ensure_ascii=False)},
                 headers={"x-acs-dingtalk-access-token": token})
    invalid = data.get("invalidStaffIdList") or []
    return data.get("processQueryKey"), invalid


def check_result(token, agent_id, task_id):
    url = OAPI + "/topapi/message/corpconversation/getsendresult?" + urllib.parse.urlencode(
        {"access_token": token})
    data = _post(url, {"agent_id": int(agent_id), "task_id": int(task_id)})
    print("送达结果：", json.dumps(data.get("result") or {}, ensure_ascii=False)[:400])


def main():
    _load_creds_file()
    ap = argparse.ArgumentParser(description="按姓名发钉钉消息（企业应用 API）")
    ap.add_argument("--name", help="接收人姓名/拼音/英文名（服务端搜索）")
    ap.add_argument("--user", help="直接指定 userid（跳过搜索，用于消歧重试）")
    ap.add_argument("--content", required=True, help="消息内容（text 或 markdown 源码）")
    ap.add_argument("--markdown", action="store_true", help="按 markdown 发送（默认纯文本）")
    ap.add_argument("--title", help="markdown 标题，默认取内容第一行")
    ap.add_argument("--exact", action="store_true", help="姓名精确匹配（默认模糊）")
    ap.add_argument("--robot", action="store_true", help="机器人单聊（≤20人，需 ROBOT_CODE）")
    ap.add_argument("--check", action="store_true", help="发送后查询真实送达（工作通知）")
    args = ap.parse_args()

    token = get_token()

    if args.user:
        userids = [args.user]
    elif args.name:
        userids, total, has_more = search_userids(token, args.name, args.exact)
        print("搜索「{}」命中 {} 人{}".format(args.name, len(userids), "（还有更多未列出）" if has_more else ""))
        if not userids:
            fail("无匹配。检查：姓名拼写；应用通讯录权限范围是否覆盖该员工；关键词需为姓名/拼音/英文名（不支持工号）")
        if len(userids) > 1:
            print("多候选（userid｜姓名｜职位），请用 --user <userid> 消歧后重试：")
            for uid, label in user_names(token, userids).items():
                print("  {}｜{}".format(uid, label))
            sys.exit(2)
    else:
        fail("需要 --name 或 --user 之一")

    if args.robot:
        robot = os.environ.get("DINGTALK_ROBOT_CODE", "")
        if not robot:
            fail("--robot 需要 DINGTALK_ROBOT_CODE（应用所配机器人的 AppKey）")
        if len(userids) > 20:
            fail("机器人单聊单次上限 20 人")
        key, invalid = send_robot_dm(token, robot, userids, args.content, args.markdown, args.title)
        print("机器人单聊已提交 processQueryKey={}，接收 {} 人".format(key, len(userids)))
        if invalid:
            print("未送达 userid（未开机器人单聊/不在可见范围/无效）：", ",".join(invalid))
    else:
        agent = os.environ.get("DINGTALK_AGENT_ID", "")
        if not agent or not agent.isdigit():
            fail("工作通知需要数字型 DINGTALK_AGENT_ID")
        if len(userids) > 100:
            fail("工作通知单次上限 100 人")
        task_id = send_work_notice(token, agent, userids, args.content, args.markdown, args.title)
        print("工作通知已提交 task_id={}，接收 {} 人".format(task_id, len(userids)))
        if args.check:
            import time
            time.sleep(3)  # 服务端入库有延迟，立即查常为空
            check_result(token, agent, task_id)
    print("USERIDS=" + ",".join(userids))


if __name__ == "__main__":
    main()
