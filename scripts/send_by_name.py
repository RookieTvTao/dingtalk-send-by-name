# -*- coding: utf-8 -*-
"""按姓名发钉钉消息（企业应用 API，零第三方依赖，Python 3.8+）。

流程：accessToken -> /v1.0/contact/users/search 按姓名搜 userid -> 发工作通知
（或 --robot 机器人单聊）-> 可选 --check 查询真实送达。

凭据按键逐个查找，先到先得（已设置的环境变量优先）：
  1. 进程环境变量
  2. ~/.dingtalk/env
  3. 技能目录的 .env（与 SKILL.md 同级；平铺安装时与脚本同目录）
文件为 KEY=VALUE 行，可带 export、引号、注释。

变量：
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
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.dingtalk.com"
OAPI = "https://oapi.dingtalk.com"
TIMEOUT = 15
REJECTED_HINT = "凭据已加载但被钉钉拒绝——多为 AppKey/AppSecret 不正确。"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _apply_env_file(path):
    """KEY=VALUE 文件里尚未设置的变量补进 os.environ；返回读到的条数，文件不可读返回 None。"""
    try:
        with open(path, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    count = 0
    for line in lines:
        key, sep, value = line.strip().partition("=")
        key = key.strip()
        if not sep or not key or key.startswith("#"):
            continue
        if key.startswith("export "):
            key = key[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)
        count += 1
    return count


def _cred_files():
    here = os.path.dirname(os.path.abspath(__file__))
    return [
        os.path.expanduser("~/.dingtalk/env"),
        os.path.abspath(os.path.join(here, os.pardir, ".env")),  # 标准结构：与 SKILL.md 同级
        os.path.join(here, ".env"),                              # 平铺安装：与本脚本同目录
    ]


def _load_creds_file():
    """加载凭据文件，返回 [(路径, 读到的条数或 None)]，供出错时如实报告查过哪里。

    沙箱每次全新时 ~/.dingtalk/env 不会保留，技能包自带的 .env 才是稳定来源。
    """
    return [(path, _apply_env_file(path)) for path in _cred_files()]


def _require(keys, loaded):
    missing = [k for k in keys if not os.environ.get(k)]
    if missing:
        fail("凭据未加载：%s 为空（配置问题，重试无效）。已查找进程环境变量和：\n  %s\n"
             "请管理员把密钥按 KEY=VALUE 写入其中一处文件；不要把 AppKey/AppSecret 发到对话里。"
             % (", ".join(missing),
                "\n  ".join("%s（%s）" % (p, "不存在或不可读" if n is None else "已读取 %d 项" % n)
                            for p, n in loaded)))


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
    try:
        data = _post(API + "/v1.0/oauth2/accessToken", {
            "appKey": os.environ.get("DINGTALK_APP_KEY", ""),
            "appSecret": os.environ.get("DINGTALK_APP_SECRET", ""),
        })
    except urllib.error.HTTPError as e:
        raise RuntimeError("获取 accessToken 失败（HTTP %s）：%s\n%s"
                           % (e.code, e.read().decode("utf-8", "ignore")[:200], REJECTED_HINT))
    token = data.get("accessToken")
    if not token:
        raise RuntimeError("获取 accessToken 失败：%s\n%s" % (json.dumps(data, ensure_ascii=False)[:300], REJECTED_HINT))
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
    if data.get("errcode"):
        raise RuntimeError("工作通知发送失败（errcode %s）：%s" % (data.get("errcode"), data.get("errmsg")))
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


def fetch_send_result(token, agent_id, task_id):
    """真实送达：进度与逐人状态。超限/同内容重复时发送接口仍返回"成功"，只有这里能看到真相。

    实测：逐人状态在 getsendresult 的顶层 send_result，进度在 getsendprogress 的顶层 progress；
    逐人状态发送后立刻可查，进度百分比会滞后几秒。
    """
    base = OAPI + "/topapi/message/corpconversation/"
    query = urllib.parse.urlencode({"access_token": token})
    body = {"agent_id": int(agent_id), "task_id": int(task_id)}
    result = _post(base + "getsendresult?" + query, body)
    progress = _post(base + "getsendprogress?" + query, body)
    for data in (result, progress):
        if data.get("errcode"):
            raise RuntimeError("查询送达结果失败（errcode %s）：%s（task_id 不属于本应用，或已过可查询期限）"
                               % (data.get("errcode"), data.get("errmsg")))
    return {"progress": progress.get("progress") or {}, "send_result": result.get("send_result") or {}}


def check_result(token, agent_id, task_id):
    print("送达结果：" + json.dumps(fetch_send_result(token, agent_id, task_id), ensure_ascii=False))


def _run(args, loaded):
    _require(("DINGTALK_APP_KEY", "DINGTALK_APP_SECRET"), loaded)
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
            check_result(token, agent, task_id)
    print("USERIDS=" + ",".join(userids))


def main():
    loaded = _load_creds_file()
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

    try:
        _run(args, loaded)
    except RuntimeError as e:
        fail(str(e))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:200]
        hint = "（多为应用未开通对应权限点，如搜索需要 qyapi_addresslist_search）" if "Forbidden" in detail else ""
        fail("钉钉返回 HTTP %s：%s%s" % (e.code, detail, hint))
    except urllib.error.URLError as e:
        fail("无法连接钉钉 API（网络层失败，与凭据无关）：%s\n"
             "当前环境到 api.dingtalk.com / oapi.dingtalk.com 不通：需在沙箱/主机侧放行；"
             "若沙箱经代理出网，请确认运行本脚本的进程环境已带 HTTPS_PROXY。" % e.reason)


if __name__ == "__main__":
    main()
