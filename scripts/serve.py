# -*- coding: utf-8 -*-
"""本地凭据网关：持有钉钉凭据，只暴露"发送"能力，密钥永不返回。

模型/AI 智能体只需 HTTP 调用本服务，全程接触不到 AppKey/AppSecret——适合把
send-by-name 能力开放给不受信任的智能体运行环境。

用法：
  python serve.py [--port 8931]        # 只监听 127.0.0.1
  # 发送（与 send_by_name.py 同参）：
  curl -s http://127.0.0.1:8931/send -H "Content-Type: application/json" \
       -d '{"name":"张三","content":"你好"}'
  # 健康检查：curl -s http://127.0.0.1:8931/health

凭据来源（优先级）：进程环境变量 > ~/.dingtalk/env（KEY=VALUE 行）。
响应：200 成功；409 多候选（body 含 candidates，用 "user" 字段重试）；4xx/5xx 失败。
"""
import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import send_by_name as core  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # 不落盘请求体（内容可能敏感），只留静默

    def _reply(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._reply(200, {"ok": True})
        else:
            self._reply(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        if self.path != "/send":
            return self._reply(404, {"ok": False, "error": "not found, use POST /send"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            req = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return self._reply(400, {"ok": False, "error": "请求体必须是 UTF-8 JSON"})
        content = str(req.get("content") or "").strip()
        if not content:
            return self._reply(400, {"ok": False, "error": "缺少 content"})
        name = str(req.get("name") or "").strip()
        user = str(req.get("user") or "").strip()
        if not name and not user:
            return self._reply(400, {"ok": False, "error": "缺少 name 或 user"})

        try:
            token = core.get_token()
            if user:
                userids = [user]
            else:
                userids, _total, _more = core.search_userids(token, name, bool(req.get("exact")))
                if not userids:
                    return self._reply(404, {"ok": False, "error": "无匹配（检查姓名/权限范围；不支持工号）"})
                if len(userids) > 1:
                    return self._reply(409, {"ok": False, "error": "多候选，请带 user 重试",
                                             "candidates": core.user_names(token, userids)})
            if req.get("robot"):
                robot = os.environ.get("DINGTALK_ROBOT_CODE", "")
                if not robot:
                    return self._reply(400, {"ok": False, "error": "robot 模式需配置 DINGTALK_ROBOT_CODE"})
                key, invalid = core.send_robot_dm(token, robot, userids, content,
                                                  bool(req.get("markdown")), req.get("title"))
                return self._reply(200, {"ok": True, "userids": userids,
                                         "process_query_key": key, "invalid_staff_ids": invalid})
            agent = os.environ.get("DINGTALK_AGENT_ID", "")
            if not agent or not agent.isdigit():
                return self._reply(400, {"ok": False, "error": "需配置数字型 DINGTALK_AGENT_ID"})
            task_id = core.send_work_notice(token, agent, userids, content,
                                            bool(req.get("markdown")), req.get("title"))
            resp = {"ok": True, "userids": userids, "task_id": task_id}
            if req.get("check"):
                import time
                time.sleep(3)
                url = core.OAPI + "/topapi/message/corpconversation/getsendresult?" + \
                    core.urllib.parse.urlencode({"access_token": token})
                resp["send_result"] = core._post(url, {"agent_id": int(agent), "task_id": int(task_id)}).get("result")
            return self._reply(200, resp)
        except core.urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:200]
            return self._reply(502, {"ok": False, "error": "钉钉返回 HTTP %s：%s" % (e.code, detail)})
        except Exception as e:
            return self._reply(500, {"ok": False, "error": str(e)[:200]})


def main():
    core._load_creds_file()
    missing = [k for k in ("DINGTALK_APP_KEY", "DINGTALK_APP_SECRET") if not os.environ.get(k)]
    if missing:
        print("缺少环境变量：%s（进程环境或 ~/.dingtalk/env）" % ",".join(missing))
        sys.exit(1)
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8931)
    args = ap.parse_args()
    print("凭据网关已启动：http://127.0.0.1:%d  （/send /health；密钥不出本进程）" % args.port)
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
