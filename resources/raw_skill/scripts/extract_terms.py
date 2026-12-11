#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
假发行业术语提取工具 (Wig Industry Terminology Extractor)

功能:
1. 从 Markdown 表格中提取多语言术语
2. 创建术语索引和反向查询
3. 验证术语表完整性
4. 支持调试模式
"""

import os
import json
import sys
import re
from typing import Dict, List, Optional, Set
from collections import defaultdict

# 默认资源路径
DEFAULT_RESOURCE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 
    'resources', 
    'Hair Inspira.md'
)

# 语言代码和关键字映射 (扩展版)
LANG_KEYWORDS = {
    'es': ['西班牙语', 'spanish', 'español', 'espanol', 'es', 'spa'],
    'en': ['英文', 'english', 'en', 'eng', '英语'],
    'zh': ['中文', 'chinese', 'zh', 'chi', '中', '简体中文', '繁体中文'],
    'fr': ['法语', 'french', 'français', 'francais', 'fr', 'fre'],
    'de': ['德语', 'german', 'deutsch', 'de', 'ger'],
    'it': ['意大利语', 'italian', 'italiano', 'it', 'ita'],
    'pt': ['葡萄牙语', 'portuguese', 'português', 'pt', 'por'],
    'ja': ['日语', 'japanese', '日本語', 'ja', 'jpn'],
    'ko': ['韩语', 'korean', '한국어', 'ko', 'kor']
}


class TerminologyExtractor:
    """术语提取器类"""
    
    def __init__(self, debug: bool = False):
        self.debug = debug
        self.terms: List[Dict[str, str]] = []
        self.index: Dict[str, List[int]] = defaultdict(list)  # 语言 -> 术语索引列表
        self.reverse_index: Dict[str, Dict[str, int]] = defaultdict(dict)  # 语言 -> {术语: 索引}
        
    def log(self, message: str, level: str = "INFO"):
        """调试日志输出"""
        if self.debug:
            print(f"[{level}] {message}", file=sys.stderr)
    
    def parse_markdown_table(self, file_path: str) -> Dict:
        """解析 Markdown 表格"""
        if not os.path.exists(file_path):
            return {"error": f"文件未找到: {file_path}"}
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                lines = content.split('\n')
        except Exception as e:
            return {"error": f"读取错误: {str(e)}"}
        
        self.log(f"成功读取文件: {file_path}, 共 {len(lines)} 行")
        
        col_map = {}
        in_table = False
        table_count = 0
        row_count = 0
        
        for line_num, line in enumerate(lines, 1):
            line = line.strip()
            
            # 空行或非表格行
            if not line.startswith('|'):
                if in_table:
                    self.log(f"第 {line_num} 行: 表格结束")
                    in_table = False
                    col_map = {}
                continue
            
            # 分割表格单元格
            parts = [p.strip() for p in line.strip('|').split('|')]
            
            # 检测表头
            if not in_table:
                col_map, found_header = self._detect_header(parts, line_num)
                if found_header:
                    in_table = True
                    table_count += 1
                    self.log(f"第 {line_num} 行: 检测到表头 (表格 #{table_count})")
                    self.log(f"列映射: {col_map}")
                    continue
            
            # 跳过分隔行 (|---|---|)
            if self._is_separator_line(line):
                self.log(f"第 {line_num} 行: 跳过分隔行")
                continue
            
            # 提取数据行
            if in_table and col_map:
                term_entry = self._extract_term_entry(parts, col_map, line_num)
                if term_entry:
                    self.terms.append(term_entry)
                    row_count += 1
                    self.log(f"第 {line_num} 行: 提取术语 #{row_count}: {term_entry}")
        
        self.log(f"解析完成: 发现 {table_count} 个表格, 提取 {len(self.terms)} 个术语")
        
        # 构建索引
        self._build_indexes()
        
        return {
            "status": "success",
            "file": file_path,
            "tables_found": table_count,
            "terms_count": len(self.terms),
            "languages": list(self.index.keys()),
            "terms": self.terms
        }
    
    def _detect_header(self, parts: List[str], line_num: int) -> tuple:
        """检测表头并创建列映射"""
        temp_map = {}
        found_header = False
        
        for idx, col_header in enumerate(parts):
            header_lower = col_header.lower().strip()
            
            # 尝试匹配每种语言
            for lang_code, keywords in LANG_KEYWORDS.items():
                if any(keyword.lower() in header_lower for keyword in keywords):
                    temp_map[lang_code] = idx
                    found_header = True
                    self.log(f"  列 {idx} ('{col_header}') -> 语言代码: {lang_code}")
                    break
        
        return temp_map, found_header
    
    def _is_separator_line(self, line: str) -> bool:
        """判断是否为分隔行"""
        # 移除 | 和 - 和空格后应该为空
        cleaned = line.replace('|', '').replace('-', '').replace(':', '').strip()
        return len(cleaned) == 0
    
    def _extract_term_entry(self, parts: List[str], col_map: Dict[str, int], line_num: int) -> Optional[Dict[str, str]]:
        """从表格行提取术语条目"""
        term_entry = {}
        has_data = False
        
        for lang_code, idx in col_map.items():
            if idx < len(parts):
                val = parts[idx].strip()
                if val:
                    term_entry[lang_code] = val
                    has_data = True
            else:
                term_entry[lang_code] = ""
        
        return term_entry if has_data else None
    
    def _build_indexes(self):
        """构建术语索引"""
        for idx, term in enumerate(self.terms):
            for lang_code, term_text in term.items():
                if term_text:
                    self.index[lang_code].append(idx)
                    # 反向索引: 术语文本 -> 术语索引
                    self.reverse_index[lang_code][term_text.lower()] = idx
        
        self.log(f"索引构建完成:")
        for lang, indices in self.index.items():
            self.log(f"  {lang}: {len(indices)} 个术语")
    
    def query_term(self, term: str, source_lang: str, target_lang: Optional[str] = None) -> Dict:
        """查询术语翻译"""
        term_lower = term.lower().strip()
        
        if source_lang not in self.reverse_index:
            return {"error": f"不支持的源语言: {source_lang}"}
        
        if term_lower not in self.reverse_index[source_lang]:
            return {"error": f"未找到术语: {term} (语言: {source_lang})"}
        
        idx = self.reverse_index[source_lang][term_lower]
        term_entry = self.terms[idx]
        
        if target_lang:
            if target_lang not in term_entry:
                return {"error": f"目标语言 {target_lang} 无对应翻译"}
            return {
                "source": term,
                "source_lang": source_lang,
                "target_lang": target_lang,
                "translation": term_entry[target_lang],
                "all_translations": term_entry
            }
        else:
            return {
                "source": term,
                "source_lang": source_lang,
                "all_translations": term_entry
            }
    
    def get_statistics(self) -> Dict:
        """获取统计信息"""
        stats = {
            "total_terms": len(self.terms),
            "languages": {},
            "completeness": {}
        }
        
        # 每种语言的术语数量
        for lang, indices in self.index.items():
            stats["languages"][lang] = len(indices)
        
        # 完整性分析 (每个术语有多少种语言)
        for term in self.terms:
            lang_count = len([v for v in term.values() if v])
            stats["completeness"][lang_count] = stats["completeness"].get(lang_count, 0) + 1
        
        return stats
    
    def validate(self) -> Dict:
        """验证术语表"""
        issues = []
        
        # 检查空术语
        for idx, term in enumerate(self.terms):
            empty_langs = [lang for lang, val in term.items() if not val]
            if empty_langs:
                issues.append({
                    "type": "missing_translation",
                    "term_index": idx,
                    "term": term,
                    "missing_languages": empty_langs
                })
        
        # 检查重复术语
        for lang, reverse_idx in self.reverse_index.items():
            term_counts = defaultdict(list)
            for term_text, idx in reverse_idx.items():
                term_counts[term_text].append(idx)
            
            for term_text, indices in term_counts.items():
                if len(indices) > 1:
                    issues.append({
                        "type": "duplicate_term",
                        "language": lang,
                        "term": term_text,
                        "indices": indices
                    })
        
        return {
            "valid": len(issues) == 0,
            "issue_count": len(issues),
            "issues": issues
        }


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='假发行业术语提取工具')
    parser.add_argument('file', nargs='?', default=DEFAULT_RESOURCE_PATH, 
                        help='术语表文件路径 (默认: resources/Hair Inspira.md)')
    parser.add_argument('--debug', '-d', action='store_true', 
                        help='启用调试模式')
    parser.add_argument('--query', '-q', type=str, 
                        help='查询术语')
    parser.add_argument('--source-lang', '-s', type=str, default='en',
                        help='源语言代码 (默认: en)')
    parser.add_argument('--target-lang', '-t', type=str,
                        help='目标语言代码')
    parser.add_argument('--stats', action='store_true',
                        help='显示统计信息')
    parser.add_argument('--validate', action='store_true',
                        help='验证术语表')
    
    # 修复 Windows 下的编码问题
    if sys.platform == 'win32':
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    
    args = parser.parse_args()
    
    # 创建提取器
    extractor = TerminologyExtractor(debug=args.debug)
    
    # 解析文件
    result = extractor.parse_markdown_table(args.file)
    
    if "error" in result:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(1)
    
    # 查询模式
    if args.query:
        query_result = extractor.query_term(args.query, args.source_lang, args.target_lang)
        print(json.dumps(query_result, ensure_ascii=False, indent=2))
        return
    
    # 统计模式
    if args.stats:
        stats = extractor.get_statistics()
        result["statistics"] = stats
    
    # 验证模式
    if args.validate:
        validation = extractor.validate()
        result["validation"] = validation
    
    # 输出结果
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
