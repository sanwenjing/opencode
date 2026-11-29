# 设置控制台编码为UTF-8
import sys
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

"""
OpenCode 非交互式部署脚本（Alpine Linux）

固化的部署方法（2026-11-29 在 192.168.31.150:2227 / Alpine 3.23.3 验证）：
  1. apk add --no-cache bash curl nodejs npm
  2. npm install -g opencode-ai@latest
  3. 定位 opencode 可执行文件
  4. 建立 /usr/local/bin/opencode 符号链接
  5. opencode --version 验证，并与 npm registry 最新版本比对

支持直接指定主机参数，也支持按名称从 remote-manager 的 hosts.yaml 读取。
"""

import argparse
import json
import os
import re
import sys
import time

import paramiko

try:
    import yaml
except ImportError:  # 允许在没有 pyyaml 时仅用命令行参数
    yaml = None

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(SKILL_DIR, "config", "config.json")
OUTPUT_DIR = os.getcwd()

VERSION_RE = re.compile(r"(\d+\.\d+\.\d+)")

DEFAULT_CONFIG = {
    "default_host": "192.168.31.150",
    "default_port": 2227,
    "default_user": "root",
    "npm_package": "opencode-ai",
    "npm_tag": "latest",
    "timeout": 1800,
    "retry": 3,
}


def load_config():
    """读取技能目录下的 config/config.json（不存在则用内置默认值）"""
    config = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                config.update(json.load(f) or {})
        except Exception as exc:
            print("警告: 读取配置文件失败，使用默认值: %s" % exc)
    return config


def load_host_from_yaml(name, hosts_file):
    """从 remote-manager 的 hosts.yaml 中按名称取主机信息"""
    if not os.path.exists(hosts_file):
        raise FileNotFoundError("主机清单不存在: %s" % hosts_file)
    if yaml is None:
        raise RuntimeError("缺少 pyyaml，无法解析 hosts.yaml，请先 pip install pyyaml")

    with open(hosts_file, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    for host in data.get("hosts", []):
        if host.get("name") == name:
            return {
                "host": host.get("host"),
                "port": int(host.get("port") or 22),
                "username": host.get("username") or "root",
                "password": host.get("password") or "",
                "private_key_path": host.get("private_key_path"),
            }
    raise KeyError("在 %s 中未找到主机: %s" % (hosts_file, name))


class Logger:
    """同时输出到控制台和日志文件"""

    def __init__(self, log_file):
        self.lines = []
        self.log_file = log_file

    def write(self, text=""):
        print(text)
        self.lines.append(text)

    def save(self):
        try:
            with open(self.log_file, "w", encoding="utf-8") as f:
                f.write("\n".join(self.lines))
            return self.log_file
        except Exception as exc:
            print("警告: 写日志失败: %s" % exc)
            return None


def connect(host, port, username, password, private_key_path=None, timeout=30):
    """建立 SSH 连接"""
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    kwargs = {"port": port, "username": username, "timeout": timeout}
    if private_key_path:
        kwargs["key_filename"] = private_key_path
    else:
        kwargs["password"] = password
    client.connect(host, **kwargs)
    return client


def run(ssh, command, log, timeout=1800):
    """执行远程命令，返回 (退出码, 输出文本)"""
    log.write("$ " + command)
    stdin, stdout, stderr = ssh.exec_command(command, timeout=timeout)
    out = stdout.read().decode("utf-8", "replace")
    err = stderr.read().decode("utf-8", "replace")
    code = stdout.channel.recv_exit_status()
    text = (out + err).strip()
    log.write(text if text else "(无输出)")
    log.write("[exit=%s]" % code)
    log.write("")
    return code, text


def run_with_retry(ssh, command, log, timeout, retry):
    """失败时重试的命令执行（应对网络抖动）"""
    last = (1, "")
    for attempt in range(1, retry + 1):
        code, text = run(ssh, command, log, timeout=timeout)
        if code == 0:
            return code, text
        last = (code, text)
        if attempt < retry:
            wait = attempt * 5
            log.write("第 %s 次执行失败，%s 秒后重试..." % (attempt, wait))
            time.sleep(wait)
    return last


def parse_version(text):
    """从命令输出中提取 x.y.z 版本号"""
    match = VERSION_RE.search(text or "")
    return match.group(1) if match else None


def find_opencode(ssh, log):
    """定位 opencode 可执行文件（优先 musl 原生二进制）"""
    code, text = run(
        ssh,
        "for p in /usr/local/bin/opencode /usr/bin/opencode /root/.opencode/bin/opencode; do "
        'test -x "$p" && echo "FOUND:$p"; done; '
        "find /usr/local/lib/node_modules/opencode-ai -type f "
        "\\( -name opencode -o -name 'opencode.exe' \\) 2>/dev/null",
        log,
        timeout=120,
    )
    candidates = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("FOUND:"):
            candidates.append(line[len("FOUND:"):])
        elif line.startswith("/"):
            candidates.append(line)

    ordered = sorted(set(candidates), key=lambda p: (0 if "musl" in p else 1, len(p)))
    for path in ordered:
        code, ver_text = run(ssh, '"%s" --version 2>&1' % path, log, timeout=120)
        version = parse_version(ver_text)
        if code == 0 and version:
            return path, version
    return None, None


def check_only(ssh, config, log):
    """仅检查当前安装状态，不做任何修改"""
    log.write("=" * 60)
    log.write("[检查] 当前环境")
    log.write("=" * 60)
    run(
        ssh,
        "cat /etc/alpine-release 2>/dev/null; uname -m; df -h / | tail -1; "
        "node -v 2>/dev/null || echo NO_NODE; "
        "npm -v 2>/dev/null || echo NO_NPM; "
        "opencode --version 2>/dev/null || echo NO_OPENCODE",
        log,
        timeout=120,
    )

    log.write("=" * 60)
    log.write("[检查] npm registry 最新版本")
    log.write("=" * 60)
    code, latest_text = run(ssh, "npm view %s version 2>&1 | tail -1" % config["npm_package"], log, timeout=180)
    latest = parse_version(latest_text) if code == 0 else None

    path, installed = find_opencode(ssh, log)
    log.write("本地路径: %s" % (path or "未找到"))
    log.write("本地版本: %s" % (installed or "未知"))
    log.write("最新版本: %s" % (latest or "查询失败"))
    if installed and latest:
        log.write("是否需要升级: %s" % ("否，已是最新" if installed == latest else "是"))
    return {"path": path, "installed": installed, "latest": latest}


def deploy(host, port, username, password, config, log,
           npm_tag="latest", skip_node_install=False,
           also_usr_bin=False, private_key_path=None):
    """执行完整部署流程"""
    result = {
        "success": False,
        "host": host,
        "port": port,
        "node_version": None,
        "npm_version": None,
        "opencode_path": None,
        "opencode_version": None,
        "latest_version": None,
        "log_file": None,
        "error": None,
    }

    timeout = int(config.get("timeout", 1800))
    retry = int(config.get("retry", 3))
    package = config.get("npm_package", "opencode-ai")

    try:
        log.write("=" * 60)
        log.write("OpenCode 非交互部署")
        log.write("目标: %s@%s:%s" % (username, host, port))
        log.write("=" * 60)
        log.write("[1/6] 建立 SSH 连接...")
        ssh = connect(host, port, username, password, private_key_path)
        log.write("SSH 连接成功")
        log.write("")

        log.write("[2/6] 环境预检")
        code, pre = run(
            ssh,
            "cat /etc/alpine-release 2>/dev/null; uname -m; df -h / | tail -1",
            log, timeout=120,
        )
        if "alpine" not in pre.lower():
            log.write("警告: 未检测到 Alpine 标识，后续 apk 命令可能失败")

        if skip_node_install:
            log.write("[3/6] 跳过 Node.js 安装（--skip-node-install）")
        else:
            log.write("[3/6] apk 安装 bash / curl / nodejs / npm")
            code, _ = run_with_retry(
                ssh,
                "apk add --no-cache bash curl nodejs npm 2>&1 | tail -20",
                log, timeout, retry,
            )
            if code != 0:
                result["error"] = "apk 安装依赖失败"
                log.write("错误: %s" % result["error"])
                ssh.close()
                result["log_file"] = log.save()
                return result

        code, ver_text = run(ssh, "node -v; npm -v; bash --version | head -1", log, timeout=120)
        if code != 0:
            result["error"] = "Node.js / npm 不可用"
            log.write("错误: %s" % result["error"])
            ssh.close()
            result["log_file"] = log.save()
            return result
        result["node_version"] = parse_version(ver_text.splitlines()[0]) if ver_text else None
        lines = [l.strip() for l in ver_text.splitlines() if l.strip()]
        if len(lines) > 1:
            result["npm_version"] = lines[1]

        log.write("[4/6] npm 安装 %s@%s" % (package, npm_tag))
        code, _ = run_with_retry(
            ssh,
            "npm install -g %s@%s 2>&1 | tail -25" % (package, npm_tag),
            log, timeout, retry,
        )
        if code != 0:
            result["error"] = "npm 安装 opencode-ai 失败"
            log.write("错误: %s" % result["error"])
            ssh.close()
            result["log_file"] = log.save()
            return result

        log.write("[5/6] 定位可执行文件并创建符号链接")
        path, version = find_opencode(ssh, log)
        if not path:
            result["error"] = "未找到 opencode 可执行文件"
            log.write("错误: %s" % result["error"])
            ssh.close()
            result["log_file"] = log.save()
            return result

        link_cmd = 'ln -sf "%s" /usr/local/bin/opencode' % path
        if also_usr_bin:
            link_cmd += '; [ -d /usr/bin ] && ln -sf "%s" /usr/bin/opencode' % path
        run(ssh, link_cmd, log, timeout=60)

        log.write("[6/6] 验证")
        code, final_text = run(ssh, "command -v opencode; opencode --version", log, timeout=180)
        final_version = parse_version(final_text)
        result["opencode_path"] = path
        result["opencode_version"] = final_version or version

        code, latest_text = run(
            ssh, "npm view %s version 2>&1 | tail -1" % package, log, timeout=180
        )
        result["latest_version"] = parse_version(latest_text) if code == 0 else None

        if final_version:
            result["success"] = True
            log.write("部署成功: opencode %s" % final_version)
            if result["latest_version"] and final_version != result["latest_version"]:
                log.write(
                    "提示: npm 最新版本为 %s，当前安装 %s，可再次执行本脚本升级"
                    % (result["latest_version"], final_version)
                )
        else:
            result["error"] = "版本验证失败"
            log.write("错误: %s" % result["error"])

        log.write("")
        log.write("SSH 登录: ssh %s@%s -p %s" % (username, host, port))
        log.write("使用命令: opencode")
        ssh.close()

    except Exception as exc:
        result["error"] = str(exc)
        log.write("异常: %s" % exc)

    result["log_file"] = log.save()
    return result


def build_parser(config):
    parser = argparse.ArgumentParser(
        description="在远程 Alpine Linux 上非交互式安装 / 升级 OpenCode",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  python deploy.py --host 192.168.31.150 --port 2227 --password admin\n"
            "  python deploy.py --host-name ai-2227 --check\n"
            "  python deploy.py --host-name ai-2227 --npm-tag latest\n"
        ),
    )
    parser.add_argument("--host", help="服务器地址")
    parser.add_argument("--port", type=int, help="SSH 端口（默认 %s）" % config["default_port"])
    parser.add_argument("--user", default=None, help="SSH 用户名（默认 %s）" % config["default_user"])
    parser.add_argument("--password", help="SSH 密码")
    parser.add_argument("--private-key", help="SSH 私钥路径（与密码二选一）")
    parser.add_argument("--host-name", help="从 hosts.yaml 按名称读取主机")
    parser.add_argument(
        "--hosts-file",
        default=os.path.join(OUTPUT_DIR, "hosts.yaml"),
        help="hosts.yaml 路径（默认当前工作目录）",
    )
    parser.add_argument("--npm-tag", default=config["npm_tag"], help="npm 版本标签或具体版本号")
    parser.add_argument("--skip-node-install", action="store_true", help="跳过 apk 安装 Node.js")
    parser.add_argument("--also-usr-bin", action="store_true", help="同时在 /usr/bin 建立软链接")
    parser.add_argument("--check", action="store_true", help="仅检查当前安装状态，不做修改")
    parser.add_argument("--log-file", help="日志文件路径（默认输出到当前工作目录）")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    return parser


def main():
    config = load_config()
    parser = build_parser(config)
    args = parser.parse_args()

    host = args.host
    port = args.port or int(config["default_port"])
    username = args.user or config["default_user"]
    password = args.password
    private_key_path = args.private_key

    if args.host_name:
        try:
            info = load_host_from_yaml(args.host_name, args.hosts_file)
        except Exception as exc:
            print("错误: %s" % exc)
            return 2
        host = host or info["host"]
        port = args.port or info["port"]
        username = args.user or info["username"]
        password = password or info["password"]
        private_key_path = private_key_path or info.get("private_key_path")

    if not host:
        print("错误: 请通过 --host 或 --host-name 指定目标主机")
        return 2
    if not password and not private_key_path:
        print("错误: 请通过 --password 或 --private-key 提供认证信息")
        return 2

    log_file = args.log_file or os.path.join(
        OUTPUT_DIR, "opencode_deploy_%s_%s.log" % (host, port)
    )
    log = Logger(log_file)

    try:
        if args.check:
            ssh = connect(host, port, username, password, private_key_path)
            info = check_only(ssh, config, log)
            ssh.close()
            log.save()
            if args.json:
                print(json.dumps(info, ensure_ascii=False))
            return 0

        result = deploy(
            host=host,
            port=port,
            username=username,
            password=password,
            config=config,
            log=log,
            npm_tag=args.npm_tag,
            skip_node_install=args.skip_node_install,
            also_usr_bin=args.also_usr_bin,
            private_key_path=private_key_path,
        )
    except Exception as exc:
        print("错误: 无法连接 %s:%s - %s" % (host, port, exc))
        return 1

    print("")
    print("=" * 60)
    print("部署结果")
    print("=" * 60)
    print("服务器: %s:%s" % (result["host"], result["port"]))
    print("Node.js: %s" % (result["node_version"] or "未知"))
    print("npm: %s" % (result["npm_version"] or "未知"))
    print("OpenCode 路径: %s" % (result["opencode_path"] or "未找到"))
    print("OpenCode 版本: %s" % (result["opencode_version"] or "未知"))
    print("npm 最新版本: %s" % (result["latest_version"] or "查询失败"))
    print("状态: %s" % ("成功" if result["success"] else "失败"))
    if result["error"]:
        print("错误: %s" % result["error"])
    print("日志: %s" % (result["log_file"] or "未保存"))

    if args.json:
        print(json.dumps(result, ensure_ascii=False))

    return 0 if result["success"] else 1


if __name__ == "__main__":
    sys.exit(main())
