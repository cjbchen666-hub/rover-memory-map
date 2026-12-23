#!/usr/bin/env python3
"""快照链路体检。

用途：在推 deploy.yml 之前（本地/探活）和 CI 构建之前，确认 deploy.yml 里引用的
aka 短链都还活着、且内容哈希与记录一致。任何一个不通过就以非零退出码报错，
并把待刷新项一次性列全——避免“链接过期 → CI 静默回退旧文件”这种隐形故障。

用法：
    python3 check_snapshot.py [deploy.yml 路径] [--code]

不带 --code 时只校验数据文件（MEM/TRAIL/STATE/RPT）；带 --code 时连
BS/CONSOLIDATE/BELIEFS 一起校验（旧配置里它们仍在 aka 上时才需要）。
"""
import hashlib
import re
import sys
import urllib.request

DATA_KEYS = ["MEM", "TRAIL", "STATE", "RPT"]
CODE_KEYS = ["BS", "CONSOLIDATE", "BELIEFS"]


def load_env(path):
    text = open(path, encoding="utf-8").read()
    env = dict(re.findall(r"^\s{2}([A-Z_]+):\s*(\S+)\s*$", text, re.M))
    if not env:
        raise SystemExit(f"未能从 {path} 解析出 env 区，请检查缩进")
    return env


def fetch(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    path = args[0] if args else "web/deploy.yml"
    with_code = "--code" in argv
    keys = DATA_KEYS + (CODE_KEYS if with_code else [])

    env = load_env(path)
    rows, failed = [], []
    for k in keys:
        url, want = env.get(k + "_URL"), env.get(k + "_SHA")
        if not url or not want:
            continue
        try:
            code, body = fetch(url)
            got = hashlib.sha256(body).hexdigest()
            if got == want:
                state = "OK"
            else:
                state = f"SHA不符(实得{got[:12]})"
                failed.append(k)
        except Exception as exc:  # 403/超时/DNS 都归到这里
            code, state = "-", f"不可达({type(exc).__name__})"
            failed.append(k)
        rows.append((k, str(code), state))

    width = max(len(r[0]) for r in rows) if rows else 8
    for k, code, state in rows:
        print(f"  {k:<{width}}  http={code:<4} {state}")

    if failed:
        print()
        print("需要刷新的项：" + ", ".join(f"{k}_URL/{k}_SHA" for k in failed))
        print("处理方式：重新上传对应文件到 aka，用返回的短链与新 sha256 更新 deploy.yml。")
        return 1
    print("\n全部快照链路正常。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
