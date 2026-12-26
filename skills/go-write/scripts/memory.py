"""Go 智能体 · 读取稿件、记录规则证据、按作品汇总。只依赖 Python 标准库。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from zipfile import ZipFile, BadZipFile


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
KIND = ("论证", "结构", "措辞", "节奏", "审校")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_docx(path):
    with ZipFile(path) as archive:
        info = archive.getinfo("word/document.xml")
        require(info.file_size < 32_000_000, "正文过大，请按章节提供。")
        xml = archive.read(info)
    require(b"<!DOCTYPE" not in xml.upper(), "不支持带 DTD 的文档。")
    root = ET.fromstring(xml)
    paragraphs = []

    def walk(node, parts=None):
        if node.tag in {W+"del", W+"moveFrom", W+"txbxContent"}:
            return
        if node.tag == W+"p":
            line = []
            for child in node:
                walk(child, line)
            paragraphs.append("".join(line))
        elif node.tag == M+"oMath" and parts is not None:
            parts.append("〔公式需核对〕")
        elif parts is not None and node.tag == W+"t":
            parts.append(node.text or "")
        elif parts is not None and node.tag in {W+"tab", W+"br", W+"cr"}:
            parts.append(" ")
        else:
            for child in node:
                walk(child, parts)

    walk(root)
    return "\n".join(paragraphs)


def read_file(path):
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return read_docx(path)
    require(suffix in {".txt", ".md"}, "请提供 DOCX、UTF-8 TXT 或 Markdown。")
    return path.read_text(encoding="utf-8-sig")


def lines(text):
    require(isinstance(text, str), "稿件应为文本。")
    result = [" ".join(p.split()) for p in unicodedata.normalize("NFC", text).splitlines() if p.strip()]
    require(result, "未提取到可用正文。")
    return result


def digest(paragraphs):
    return hashlib.sha256("\n".join(paragraphs).encode()).hexdigest()


def validate(observations, before, after, known):
    require(isinstance(observations, list) and 1 <= len(observations) <= 40,
            "每批需有 1 至 40 条可验证观察。")
    sources = ("\n".join(before), "\n".join(after))
    seen = set()
    for obs in observations:
        require(isinstance(obs, dict) and set(obs) == {"id", "vote", "kind", "scope", "rule", "why", "a", "b"},
                "观察字段应为 id vote kind scope rule why a b。")
        require(all(isinstance(obs[k], str) for k in ("id", "vote", "kind", "scope", "rule", "why")),
                "文字字段类型错误。")
        key = obs["id"]
        require(re.fullmatch(r"[a-z][a-z0-9-]{1,47}", key) and key not in seen, "规则编号无效或重复。")
        seen.add(key)
        require(obs["vote"] in ("+", "-") and obs["kind"] in KIND, "未知方向或分类。")
        if key in known:
            require(all(obs[k] == known[key][k] for k in ("kind", "scope", "rule")),
                    "沿用编号时请保留原分类、范围与规则，修正范围请另立新编号。")
        else:
            require(obs["vote"] == "+", "不能反驳尚不存在的规则。")
        for k, limit in (("scope", 48), ("rule", 140), ("why", 100)):
            value = obs[k]
            require(1 <= len(value.strip()) <= limit and value.isprintable(), f"{k} 长度或字符不合规。")
            require(not re.search(r"https?://|@|[A-Za-z]:[\\/]|[\d]{8,}", value), "请去除地址和标识信息。")
            require(not any(value[i:i+14] in source for source in sources
                            for i in range(len(value)-13)), "存在连续原文，请进一步抽象。")
        for side, body in (("a", before), ("b", after)):
            refs = obs[side]
            require(isinstance(refs, list) and len(refs) <= 30 and
                    all(type(n) is int and 1 <= n <= len(body) for n in refs), "段落编号越界。")
        require(obs["a"] or obs["b"], "至少需要一侧的段落编号。")
        if obs["a"] and obs["b"]:
            require([before[i-1] for i in obs["a"]] != [after[i-1] for i in obs["b"]]
                    or obs["a"] != obs["b"], "所引段落没有变化。")


def load_records(folder):
    records = {}
    for path in sorted(folder.glob("*.json")):
        event = json.loads(path.read_text(encoding="utf-8"))
        require(event["version"] == 1 and path.stem == digest(event["pair"]),
                "记录版本或指纹不匹配，请检查本地记录。")
        records[path.stem] = event
    return records


def summarize(records):
    rules = {}
    for event in records.values():
        for obs in event["observations"]:
            item = rules.setdefault(obs["id"], {k: obs[k] for k in ("kind", "scope", "rule")})
            require(all(item[k] == obs[k] for k in ("kind", "scope", "rule")), "检测到同编号异义。")
            item.setdefault(obs["vote"], set()).add(event["work"])
    for item in rules.values():
        yes, no = (len(item.pop(v, set())) for v in ("+", "-"))
        item.update(support=yes, counter=no,
                    status="待复核" if no else ("稳定" if yes >= 2 else "候选"))
    return dict(sorted(rules.items()))


def learn(folder, data, a, b):
    require(set(data) == {"work", "observations"}, "只接受 work 与 observations。")
    require(isinstance(data["work"], str) and re.fullmatch(r"w[0-9]{3,8}", data["work"]),
            "请用 w001 等匿名作品编号。")
    records = load_records(folder)
    pair = [digest(a), digest(b)]
    require(pair[0] != pair[1], "两稿正文相同，未学习。")
    key = digest(pair)
    if key in records:
        return {"result": "重复稿件，未新增", "work": records[key]["work"]}
    for event in records.values():
        require(event["pair"] != pair[::-1], "检测到两稿顺序颠倒。")
        if set(event["pair"]) & set(pair):
            require(data["work"] == event["work"], "有关联的稿件请沿用 " + event["work"])
    validate(data["observations"], a, b, summarize(records))
    event = dict(data, version=1, pair=pair)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / (key + ".json")
    payload = json.dumps(event, ensure_ascii=False, indent=2) + "\n"
    with path.open("x", encoding="utf-8") as stream:
        stream.write(payload)
    current = load_records(folder)
    require(current[key] == event, "写入后核对失败。")
    return {"result": "已新增", "work": data["work"], "batches": len(current),
            "rules": summarize(current)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["inspect", "learn", "show", "evidence"])
    parser.add_argument("files", nargs="*", type=Path)
    args = parser.parse_args()
    base = (Path.home() / ".go-writing").resolve()
    folder = (base / "v1").resolve()
    require(folder.parent == base and not any((p / ".git").exists() for p in (folder, *folder.parents)),
            "规则目录必须位于 Git 仓库之外。")
    require(not Path(__file__).resolve().is_relative_to(base), "请将程序与规则库分开。")
    records = load_records(folder)
    if args.action in ("show", "evidence"):
        require(not args.files, "查看规则无需稿件。")
        if args.action == "evidence":
            return list(records.values())
        return {"batches": len(records), "works": sorted({e["work"] for e in records.values()}),
                "rules": summarize(records)}
    require(len(args.files) in (0, 2), "请按原稿、修订稿的顺序给出两个文件。")
    data = {}
    if args.action == "learn" or not args.files:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        require(isinstance(data, dict), "标准输入需为 JSON 对象。")
    if args.files:
        a, b = [lines(read_file(p)) for p in args.files]
    else:
        a, b = lines(data.pop("before")), lines(data.pop("after"))
    if args.action == "inspect":
        pair = [digest(a), digest(b)]
        require(pair[0] != pair[1], "两稿正文相同。")
        return {"duplicate": digest(pair) in records,
                "related": sorted({r["work"] for r in records.values() if set(pair) & set(r["pair"])}),
                "A": dict(enumerate(a, 1)), "B": dict(enumerate(b, 1))}
    return learn(folder, data, a, b)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(json.dumps(main(), ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, BadZipFile, ET.ParseError) as exc:
        sys.exit("Go: " + str(exc))
