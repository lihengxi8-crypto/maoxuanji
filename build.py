#!/usr/bin/env python3
"""
构建脚本：将 articles.json 数据嵌入 index.html
"""

import json
from pathlib import Path


def build():
    base_dir = Path(__file__).parent

    # 读取文章数据
    articles_path = base_dir / "articles.json"
    with open(articles_path, "r", encoding="utf-8") as f:
        articles = json.load(f)

    print(f"读取了 {len(articles)} 篇文章")

    # 计算总字数
    total_words = sum(a.get("word_count", 0) for a in articles)
    print(f"总字数：{total_words:,}")

    # 读取 HTML 模板
    template_path = base_dir / "template.html"
    with open(template_path, "r", encoding="utf-8") as f:
        html_content = f.read()

    # 将数据转换为 JSON 字符串（紧凑格式以减小文件大小）
    articles_json = json.dumps(articles, ensure_ascii=False, separators=(",", ":"))

    # 替换占位符
    html_content = html_content.replace(
        "__ARTICLES_DATA_PLACEHOLDER__",
        articles_json
    )

    # 写入最终的 HTML 文件（覆盖原 index.html）
    output_path = base_dir / "index.html"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    # 计算文件大小
    file_size = output_path.stat().st_size
    print(f"生成文件：{output_path}")
    print(f"文件大小：{file_size / 1024 / 1024:.2f} MB")
    print("✓ 双击 index.html 即可在浏览器中打开阅读")


if __name__ == "__main__":
    build()
