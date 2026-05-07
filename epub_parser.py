#!/usr/bin/env python3
"""
毛泽东选集 EPUB 解析器
提取所有文章的标题、正文、日期、注释，输出结构化 JSON 数据
"""

import json
import re
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from html.parser import HTMLParser


# 核心文章列表（约20篇最重要的文章）
CORE_ARTICLES = {
    "中国社会各阶级的分析",
    "湖南农民运动考察报告",
    "中国的红色政权为什么能够存在？",
    "井冈山的斗争",
    "星星之火，可以燎原",
    "反对本本主义",
    "实践论",
    "矛盾论",
    "论持久战",
    "中国革命和中国共产党",
    "新民主主义论",
    "改造我们的学习",
    "整顿党的作风",
    "反对党八股",
    "在延安文艺座谈会上的讲话",
    "为人民服务",
    "愚公移山",
    "论联合政府",
    "纪念白求恩",
    "论人民民主专政",
}

# 主题分类规则（关键词匹配）
THEME_RULES = {
    "哲学思想": ["实践论", "矛盾论", "辩证法", "唯物论", "认识论", "哲学"],
    "军事战略": ["持久战", "游击", "战争", "战略", "战术", "军事", "作战", "围剿"],
    "政治理论": ["民主主义", "革命", "政权", "政治", "国家", "阶级", "联合政府", "人民民主专政"],
    "党的建设": ["整顿", "作风", "自由主义", "党八股", "团结", "批评", "自我批评"],
    "经济建设": ["经济", "生产", "合作社", "组织起来", "农业", "工业"],
    "文化教育": ["文艺", "文化", "教育", "知识分子", "改造"],
    "农民问题": ["农民", "土地", "农村"],
    "国际问题": ["国际", "帝国主义", "白求恩", "世界"],
}

# 历史时期关键词
PERIOD_KEYWORDS = [
    "第一次国内革命战争时期",
    "第二次国内革命战争时期",
    "抗日战争时期",
    "第三次国内革命战争时期",
]


@dataclass
class Article:
    """文章数据结构"""
    id: str
    title: str
    volume: int
    period: str
    date: str
    date_iso: str
    tags: list[str] = field(default_factory=list)
    is_core: bool = False
    word_count: int = 0
    content: str = ""
    notes: list[str] = field(default_factory=list)


class ContentParser(HTMLParser):
    """HTML 内容解析器"""
    def __init__(self):
        super().__init__()
        self.title = ""
        self.paragraphs = []
        self.notes = []
        self.current_text = []
        self.in_title = False
        self.in_note = False
        self.tag_stack = []

    def handle_starttag(self, tag, attrs):
        self.tag_stack.append(tag)
        attrs_dict = dict(attrs)

        if tag in ('h1', 'h2', 'h3', 'h4'):
            self.in_title = True
            self.current_text = []
        elif tag == 'p':
            self.current_text = []
            # 检查是否是注释段落
            span_id = attrs_dict.get('id', '')
            if 'wzyy' in span_id.lower():
                self.in_note = True

    def handle_endtag(self, tag):
        if self.tag_stack and self.tag_stack[-1] == tag:
            self.tag_stack.pop()

        if tag in ('h1', 'h2', 'h3', 'h4'):
            text = ''.join(self.current_text).strip()
            if text and not self.title:
                self.title = text
            self.in_title = False
            self.current_text = []
        elif tag == 'p':
            text = ''.join(self.current_text).strip()
            if text:
                # 检查是否是注释（以 [数字] 开头）
                if re.match(r'^\[\d+\]', text) or self.in_note:
                    self.notes.append(text)
                else:
                    self.paragraphs.append(text)
            self.current_text = []
            self.in_note = False

    def handle_data(self, data):
        if self.tag_stack:
            self.current_text.append(data)


def parse_chinese_date(date_str: str) -> str:
    """解析中文日期为 ISO 格式 (YYYY-MM)"""
    if not date_str:
        return ""

    # 中文数字映射
    cn_nums = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5",
               "六": "6", "七": "7", "八": "8", "九": "9", "十": "10",
               "〇": "0", "○": "0"}

    # 提取年份
    year_match = re.search(r"([一二三四五六七八九〇○]+)年", date_str)
    if year_match:
        year_cn = year_match.group(1)
        year = ""
        for char in year_cn:
            year += cn_nums.get(char, char)
        year = year.zfill(4)
    else:
        return ""

    # 提取月份
    month_match = re.search(r"([一二三四五六七八九十]+)月", date_str)
    if month_match:
        month_cn = month_match.group(1)
        if month_cn in cn_nums:
            month = cn_nums[month_cn].zfill(2)
        elif month_cn == "十":
            month = "10"
        elif month_cn.startswith("十"):
            rest = month_cn[1:]
            if rest in cn_nums:
                month = str(10 + int(cn_nums[rest])).zfill(2)
            else:
                month = "10"
        else:
            month = "01"
    else:
        month = "01"

    return f"{year}-{month}"


def classify_themes(title: str, content: str) -> list[str]:
    """根据标题和内容分类主题"""
    themes = []
    text = title + content[:2000]

    for theme, keywords in THEME_RULES.items():
        for kw in keywords:
            if kw in text:
                themes.append(theme)
                break

    return themes if themes else ["政治理论"]


def is_subsection(title: str) -> bool:
    """判断是否是子章节标题"""
    # 匹配：一、二、三... 或 第一章、第二章... 或 （一）（二）...
    patterns = [
        r'^[一二三四五六七八九十]+[、\s]',  # 一、二、
        r'^第[一二三四五六七八九十]+[章节]',  # 第一章
        r'^[（(][一二三四五六七八九十]+[）)]',  # （一）
        r'^\d+[、.\s]',  # 1、2、
    ]
    for pattern in patterns:
        if re.match(pattern, title):
            return True
    return False


def is_period_marker(title: str) -> bool:
    """判断是否是历史时期标记"""
    for period in PERIOD_KEYWORDS:
        if period in title:
            return True
    if "时期" in title and ("著作" in title or len(title) < 20):
        return True
    return False


def parse_nav(content: bytes) -> list[dict]:
    """解析导航文件，获取文章结构"""
    content_str = content.decode('utf-8')

    # 提取所有链接和标题
    pattern = r'<a href="xhtml/(C\d-[^"]+)">([^<]+)</a>'
    matches = re.findall(pattern, content_str)

    entries = []
    for href, title in matches:
        title = title.strip()
        # 提取卷次
        volume = int(href[1]) if href[0] == 'C' else 0
        entries.append({
            'href': href,
            'title': title,
            'volume': volume,
        })

    return entries


def parse_xhtml_content(content: bytes) -> tuple[str, str, list[str]]:
    """解析 XHTML 内容"""
    try:
        content_str = content.decode('utf-8')
    except:
        content_str = content.decode('gbk', errors='ignore')

    parser = ContentParser()
    try:
        parser.feed(content_str)
    except:
        pass

    text = '\n\n'.join(parser.paragraphs)
    return parser.title, text, parser.notes


def parse_epub(epub_path: str) -> list[Article]:
    """解析 EPUB 文件，提取所有文章"""
    articles = []

    with zipfile.ZipFile(epub_path, 'r') as zf:
        # 获取所有文件
        all_files = zf.namelist()
        xhtml_files = {f.split('/')[-1]: f for f in all_files
                       if 'chapter' in f.lower() and f.startswith('EPUB/xhtml/')}

        # 解析导航文件
        nav_content = zf.read('EPUB/nav.xhtml')
        nav_entries = parse_nav(nav_content)

        current_period = ""
        current_main_article = None
        article_idx = 0

        for entry in nav_entries:
            href = entry['href']
            nav_title = entry['title']
            volume = entry['volume']

            # 跳过封面和版权
            if 'cover' in href.lower() or 'copyright' in href.lower():
                continue

            # 检查是否是历史时期标记
            if is_period_marker(nav_title):
                current_period = nav_title.replace("的著作", "").strip()
                # 尝试规范化时期名称
                for period in PERIOD_KEYWORDS:
                    if period in current_period:
                        current_period = period
                        break
                continue

            # 读取文件内容
            filepath = f"EPUB/xhtml/{href}"
            if filepath not in all_files:
                continue

            try:
                content = zf.read(filepath)
                file_title, text, notes = parse_xhtml_content(content)
            except:
                continue

            if not text or len(text) < 50:
                continue

            # 使用导航标题（更准确）
            title = nav_title

            # 检查是否是子章节
            if is_subsection(title):
                # 合并到上一篇主文章
                if current_main_article:
                    current_main_article['content'] += f"\n\n## {title}\n\n{text}"
                    current_main_article['notes'].extend(notes)
                    current_main_article['word_count'] = len(current_main_article['content'])
                continue

            # 提取日期
            date = ""
            date_match = re.search(r'[（(]([一二三四五六七八九〇○]+年[一二三四五六七八九十]*月[^）)]*)[）)]', text[:300])
            if date_match:
                date = date_match.group(1)

            article_idx += 1
            article = {
                'id': f"v{volume}-{article_idx:03d}",
                'title': title,
                'volume': volume,
                'period': current_period,
                'date': date,
                'date_iso': parse_chinese_date(date),
                'tags': classify_themes(title, text),
                'is_core': any(core in title for core in CORE_ARTICLES),
                'word_count': len(text),
                'content': text,
                'notes': notes,
            }

            articles.append(article)
            current_main_article = article

    # 转换为 Article 对象
    return [Article(**a) for a in articles]


def main():
    epub_path = Path(__file__).parent / "毛泽东选集(全四卷).epub"

    if not epub_path.exists():
        print(f"错误：找不到文件 {epub_path}")
        return

    print(f"正在解析 {epub_path}...")
    articles = parse_epub(str(epub_path))

    print(f"共提取 {len(articles)} 篇文章")

    # 统计信息
    volumes = {}
    for a in articles:
        volumes[a.volume] = volumes.get(a.volume, 0) + 1

    for v in sorted(volumes.keys()):
        print(f"  第{v}卷：{volumes[v]} 篇")

    core_count = sum(1 for a in articles if a.is_core)
    print(f"  核心文章：{core_count} 篇")

    # 列出核心文章
    print("\n核心文章列表：")
    for a in articles:
        if a.is_core:
            print(f"  - {a.title}")

    # 输出 JSON
    output_path = Path(__file__).parent / "articles.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump([asdict(a) for a in articles], f, ensure_ascii=False, indent=2)

    print(f"\n数据已保存到 {output_path}")

    # 输出前几篇文章的标题作为检查
    print("\n前10篇文章：")
    for a in articles[:10]:
        print(f"  [{a.id}] {a.title} ({a.word_count}字)")


if __name__ == "__main__":
    main()
