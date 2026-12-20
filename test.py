#!/usr/bin/env python3
import urllib.request
import re
import base64
import os
from datetime import datetime

OUTPUT_DIR = "output"
INPUT_URL = "https://bbs.tyfx.dpdns.org/fty/input.txt"


def log(msg):
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}")


def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "okhttp/3.12.13"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


SPIDER_RE = re.compile(
    r'"spider"\s*:\s*"(https?://[^";]+?/([^/";]+?);md5;([^"]+))"'
)


def extract_json_from_binary(text):
    n = len(text)
    for start in range(n):
        if text[start] != '{':
            continue

        depth = 0
        in_str = False
        escape = False
        i = start
        end = -1

        while i < n:
            ch = text[i]
            if in_str:
                if escape:
                    escape = False
                elif ch == '\\':
                    escape = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth == 0:
                        end = i
                        break
            i += 1

        if end == -1:
            continue

        candidate = text[start:end + 1]
        if '"spider"' in candidate and len(candidate) > 10:
            return candidate, start, end

    return None, -1, -1


def process_spider(json_text, save_path):
    """下载 spider 文件，替换为 ./<save_path去后缀>.jar;md5;xxx"""
    changed = False
    base_dir = os.path.dirname(save_path) or "."
    jar_name = os.path.splitext(os.path.basename(save_path))[0] + ".jar"
    jar_rel = f"./{jar_name}"

    def repl(m):
        nonlocal changed
        full_url, filename, md5 = m.group(1), m.group(2), m.group(3)
        real_url = full_url.split(";md5;")[0]
        spider_path = os.path.join(base_dir, jar_name)
        try:
            raw = http_get(real_url)
            with open(spider_path, "wb") as f2:
                f2.write(raw)
            log(f"  spider 文件已下载：{spider_path}，大小 {len(raw)} 字节")
        except Exception as e:
            log(f"  spider 文件下载失败 {real_url}: {e}")
            return m.group(0)
        changed = True
        return f'"spider":"{jar_rel};md5;{md5}"'

    new_text = SPIDER_RE.sub(repl, json_text)
    return new_text, changed


def save_json_and_process(json_text, save_path):
    new_text, changed = process_spider(json_text, save_path)
    with open(save_path, "w", encoding="utf-8") as f:
        f.write(new_text)
    log(f"保存 JSON：{save_path}，大小 {os.path.getsize(save_path)} 字节"
        + ("（spider 已替换）" if changed else "（无 spider 替换）"))


def save_binary_as_jar(raw, save_path):
    jar_path = os.path.splitext(save_path)[0] + ".jar"
    with open(jar_path, "wb") as f:
        f.write(raw)
    log(f"未找到 JSON，已原样保存为 jar：{jar_path}，大小 {os.path.getsize(jar_path)} 字节")


def download(url, save_path):
    raw = http_get(url)

    if raw.lstrip()[:1] in (b'{', b'['):
        json_text = raw.decode('utf-8', errors='ignore')
        save_json_and_process(json_text, save_path)
        return

    text = raw.decode('latin-1', errors='ignore')

    match = re.search(r'[A-Za-z0-9]{8}\*\*', text)
    if match:
        b64_str = text[match.end():].strip()
        padding = len(b64_str) % 4
        if padding:
            b64_str += '=' * (4 - padding)
        try:
            decoded = base64.b64decode(b64_str)
            json_text = decoded.decode('utf-8')
            save_json_and_process(json_text, save_path)
            return
        except Exception as e:
            log(f"Base64 解码失败，尝试提取 JSON：{e}")

    json_candidate, start, end = extract_json_from_binary(text)
    if json_candidate is None:
        save_binary_as_jar(raw, save_path)
        return

    log(f"从二进制中提取 JSON：偏移 {start}~{end}，长度 {len(json_candidate)}")
    save_json_and_process(json_candidate, save_path)


def load_input_files():
    raw = http_get(INPUT_URL)
    text = raw.decode('utf-8', errors='ignore')
    files = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if '|' not in line:
            continue
        url, filename = line.split('|', 1)
        url = url.strip()
        filename = filename.strip()
        if not url or not filename:
            continue
        files.append((url, os.path.join(OUTPUT_DIR, filename)))
    return files


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    try:
        files = load_input_files()
    except Exception as e:
        log(f"获取输入列表失败 {INPUT_URL}: {e}")
        return
    log(f"从 input.txt 读取到 {len(files)} 个源")
    for url, save_path in files:
        try:
            download(url, save_path)
        except Exception as e:
            log(f"下载失败 {url}: {e}")


if __name__ == "__main__":
    main()
