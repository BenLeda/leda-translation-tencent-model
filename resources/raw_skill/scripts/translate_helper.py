#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
翻译辅助工具 (Translation Helper Tool)

功能:
1. 术语查询
2. 批量术语查询
3. 文本中术语识别
4. 生成翻译建议
"""

import os
import sys
import json
import re
from typing import List, Dict, Tuple
from pathlib import Path

# 添加父目录到路径以导入 extract_terms
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_terms import TerminologyExtractor, DEFAULT_RESOURCE_PATH


class TranslationHelper:
    """翻译辅助类"""
    
    def __init__(self, extractor: TerminologyExtractor):
        self.extractor = extractor
    
    def query_term(self, term: str, source_lang: str, target_lang: str = None) -> dict:
        """查询单个术语"""
        return self.extractor.query_term(term, source_lang, target_lang)
    
    def identify_terms_in_text(self, text: str, source_lang: str) -> List[Tuple[str, dict]]:
        """识别文本中的术语"""
        if source_lang not in self.extractor.reverse_index:
            return []
        
        identified = []
        text_lower = text.lower()
        
        # 按术语长度降序排序,优先匹配长术语
        terms_sorted = sorted(
            self.extractor.reverse_index[source_lang].items(),
            key=lambda x: len(x[0]),
            reverse=True
        )
        
        for term_lower, idx in terms_sorted:
            if term_lower in text_lower:
                term_entry = self.extractor.terms[idx]
                identified.append((term_lower, term_entry))
        
        # 去重
        seen = set()
        unique_identified = []
        for term, entry in identified:
            if term not in seen:
                seen.add(term)
                unique_identified.append((term, entry))
        
        return unique_identified
    
    def generate_translation_suggestions(self, text: str, source_lang: str, target_lang: str) -> dict:
        """生成翻译建议"""
        identified_terms = self.identify_terms_in_text(text, source_lang)
        
        suggestions = {
            "source_text": text,
            "source_lang": source_lang,
            "target_lang": target_lang,
            "identified_terms_count": len(identified_terms),
            "term_mappings": []
        }
        
        for term, entry in identified_terms:
            mapping = {
                "source_term": term,
                "target_term": entry.get(target_lang, ""),
                "all_translations": entry
            }
            suggestions["term_mappings"].append(mapping)
        
        return suggestions
    
    def batch_query(self, terms: List[str], source_lang: str, target_lang: str = None) -> List[dict]:
        """批量查询术语"""
        results = []
        for term in terms:
            result = self.query_term(term, source_lang, target_lang)
            results.append({
                "query": term,
                "result": result
            })
        return results


def print_query_result(result: dict):
    """打印查询结果"""
    if "error" in result:
        print(f"❌ 错误: {result['error']}")
        return
    
    print("\n" + "="*60)
    print("术语查询结果")
    print("="*60)
    print(f"源术语: {result['source']}")
    print(f"源语言: {result['source_lang']}")
    
    if 'target_lang' in result:
        print(f"目标语言: {result['target_lang']}")
        print(f"翻译: {result['translation']}")
    
    print("\n所有翻译:")
    for lang, translation in result['all_translations'].items():
        if translation:
            print(f"  {lang}: {translation}")
    print("="*60 + "\n")


def print_suggestions(suggestions: dict):
    """打印翻译建议"""
    print("\n" + "="*60)
    print("翻译建议")
    print("="*60)
    print(f"源文本: {suggestions['source_text']}")
    print(f"源语言: {suggestions['source_lang']}")
    print(f"目标语言: {suggestions['target_lang']}")
    print(f"识别到的术语数: {suggestions['identified_terms_count']}")
    
    if suggestions['term_mappings']:
        print("\n术语映射:")
        for idx, mapping in enumerate(suggestions['term_mappings'], 1):
            print(f"\n  {idx}. {mapping['source_term']}")
            if mapping['target_term']:
                print(f"     → {mapping['target_term']}")
            else:
                print(f"     → (目标语言无对应翻译)")
            
            # 显示其他可用翻译
            other_langs = {k: v for k, v in mapping['all_translations'].items() 
                          if k != suggestions['source_lang'] and k != suggestions['target_lang'] and v}
            if other_langs:
                print(f"     其他翻译: {', '.join([f'{k}={v}' for k, v in other_langs.items()])}")
    else:
        print("\n未识别到任何术语")
    
    print("="*60 + "\n")


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='翻译辅助工具')
    parser.add_argument('file', nargs='?', default=DEFAULT_RESOURCE_PATH,
                        help='术语表文件路径 (默认: resources/Hair Inspira.md)')
    parser.add_argument('--query', '-q', type=str,
                        help='查询术语')
    parser.add_argument('--text', '-t', type=str,
                        help='分析文本中的术语')
    parser.add_argument('--source-lang', '-s', type=str, default='en',
                        help='源语言代码 (默认: en)')
    parser.add_argument('--target-lang', '-T', type=str,
                        help='目标语言代码')
    parser.add_argument('--batch', '-b', type=str,
                        help='批量查询术语 (逗号分隔)')
    parser.add_argument('--json', action='store_true',
                        help='以 JSON 格式输出')
    parser.add_argument('--debug', '-d', action='store_true',
                        help='启用调试模式')
    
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
        print(f"错误: {result['error']}", file=sys.stderr)
        sys.exit(1)
    
    # 创建翻译辅助器
    helper = TranslationHelper(extractor)
    
    # 单个术语查询
    if args.query:
        result = helper.query_term(args.query, args.source_lang, args.target_lang)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print_query_result(result)
        return
    
    # 文本分析
    if args.text:
        if not args.target_lang:
            print("错误: 文本分析需要指定目标语言 (--target-lang)", file=sys.stderr)
            sys.exit(1)
        
        suggestions = helper.generate_translation_suggestions(args.text, args.source_lang, args.target_lang)
        if args.json:
            print(json.dumps(suggestions, ensure_ascii=False, indent=2))
        else:
            print_suggestions(suggestions)
        return
    
    # 批量查询
    if args.batch:
        terms = [t.strip() for t in args.batch.split(',')]
        results = helper.batch_query(terms, args.source_lang, args.target_lang)
        if args.json:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        else:
            for item in results:
                print(f"\n查询: {item['query']}")
                print_query_result(item['result'])
        return
    
    # 如果没有指定任何操作,显示帮助
    parser.print_help()


if __name__ == "__main__":
    main()
