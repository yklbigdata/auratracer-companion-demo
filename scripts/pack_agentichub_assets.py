"""离线校验和打包三个 Agentic Hub 资产，仅依赖 Python 标准库。"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "ecosystem/assets"
SKILL = "auratracer-readonly-skill"
MCP = "auratracer-readonly-mcp"
TEAM = "news-verifier-critic-team"

# 显式列出上传内容，避免将缓存、本地配置或临时文件带入包内。
FILES = {
    SKILL: ("SKILL.md", "examples/sample_queries.json"),
    MCP: ("README.md", "mcp.json", "server.py"),
    TEAM: ("README.md", "SKILL.md", "fixtures/consensus_cases.json", "verifier_critic_pack.py"),
}
SECRET = re.compile(
    r"-----BEGIN [\w ]*PRIVATE KEY-----|\b(?:gh[pousr]_|github_pat_|sk-)[\w-]{16,}"
    r"|AKIA[A-Z0-9]{16}|Bearer\s+[\w.-]{12,}"
    r"""|(?:api[_-]?key|token|password|secret)["']?\s*[:=]\s*["']?(?!offline-no-network\b)[\w./+=-]{8,}""",
    re.IGNORECASE,
)


def check_keys(pairs):
    for key, _ in pairs:
        if key.lower() == "content_text" or key.lower().endswith("_content_text"):
            raise ValueError("公开样例中发现正文键")
    return dict(pairs)


def validate_skill(name: str, markdown: str) -> None:
    """只接受这两个资产使用的单行标量和固定缩进的角色列表。"""
    header = re.match(r"---\n(.*?)\n---(?:\n|$)", markdown.replace("\r\n", "\n"), re.S)
    if not header:
        raise ValueError(f"{name}: 缺少 SKILL.md 元数据")
    fields = {}
    roles = []
    lines = iter(header[1].splitlines())
    for line in lines:
        if line.startswith("  - id: ") and fields.get("roles") == "":
            role = line.removeprefix("  - id: ")
            description = next(lines, "")
            if not re.fullmatch(r"[a-z][a-z0-9-]*", role) or not re.fullmatch(
                r"    description: [^#\s].*", description
            ):
                raise ValueError(f"{name}: 角色 id、描述或缩进错误")
            roles.append(role)
            continue
        key, sep, value = line.partition(":")
        if not sep or key in fields or not re.fullmatch(r"[a-z_]+", key):
            raise ValueError(f"{name}: 元数据键或缩进错误")
        fields[key] = value.strip()
    if fields.get("name") != name or not fields.get("description"):
        raise ValueError(f"{name}: SKILL.md 名称或描述错误")
    if name == TEAM and (
        fields.get("kind") != "swarm-skill" or len(roles) < 2 or len(set(roles)) != len(roles)
    ):
        raise ValueError(f"{name}: 需要 swarm-skill 和至少两个不同的角色 id")


def collect(name: str) -> dict[str, bytes]:
    folder = ASSETS / name
    paths = {file: folder / file for file in ("manifest.json", *FILES[name])}
    if name == MCP:
        paths["data/seed_events.json"] = ROOT / "data/seed_events.json"

    if name == TEAM:
        for module in ("__init__", "corpus", "diff_engine", "rails", "schema"):
            relative = f"src/auratracer_companion/{module}.py"
            paths[relative] = ROOT / relative

    files = {}
    for relative, path in paths.items():
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"{name}: 缺少文件或存在符号链接 {relative}")
        data = path.read_bytes()
        if SECRET.search(data.decode("utf-8")):
            raise ValueError(f"{name}: {relative} 疑含密钥")
        files[relative] = data

    manifest = json.loads(files["manifest.json"])
    if manifest.get("name") != name or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", name):
        raise ValueError(f"{name}: manifest.json 名称不符合目录规范")
    expected = {MCP: "mcp", TEAM: "agent_group"}.get(name)
    if expected and manifest.get("package_type") != expected:
        raise ValueError(f"{name}: package_type 应为 {expected}")
    if name == MCP:
        config = json.loads(files["mcp.json"])["mcpServers"][name]
        command = config.get("command")
        if not isinstance(command, str) or not command.strip():
            raise ValueError(f"{name}: mcp.json 缺少 command")
        json.loads(files["data/seed_events.json"], object_pairs_hook=check_keys)
    else:
        validate_skill(name, files["SKILL.md"].decode("utf-8"))
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("dist/agentichub"), help="资产包输出目录")
    parser.add_argument("--validate-only", action="store_true", help="仅校验，不写文件")
    args = parser.parse_args()
    try:
        packages = {name: collect(name) for name in FILES}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(f"校验失败：{exc}")

    for name, files in packages.items():
        print(f"{name} 校验通过")
        if args.validate_only:
            continue
        args.output.mkdir(parents=True, exist_ok=True)
        path = args.output / f"{name}.zip"
        with ZipFile(path, "w") as archive:
            for relative, data in sorted(files.items()):
                # 固定元数据，使相同输入在同一环境下可复现。
                archive.writestr(ZipInfo(relative), data, compress_type=ZIP_DEFLATED)
        print(f"{path} SHA-256: {hashlib.sha256(path.read_bytes()).hexdigest()}")
        print(f"手动上传命令：agentichub publish --file {shlex.quote(str(path))}")


if __name__ == "__main__":
    main()
