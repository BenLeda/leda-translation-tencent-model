#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
术语验证工具 (Terminology Validation Tool)

功能:
1. 验证术语表的完整性
2. 检查缺失的翻译
3. 识别重复术语
4. 生成验证报告
"""

import os
import sys
import json
from pathlib import Path

# 添加父目录到路径以导入 extract_terms
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract_terms import TerminologyExtractor, DEFAULT_RESOURCE_PATH


def generate_validation_report(extractor: TerminologyExtractor) -> dict:
    """生成详细的验证报告"""
    validation = extractor.validate()
    stats = extractor.get_statistics()
    
    report = {
        "summary": {
            "total_terms": stats["total_terms"],
            "languages": stats["languages"],
            "validation_status": "通过" if validation["valid"] else "失败",
            "issue_count": validation["issue_count"]
        },
        "completeness_analysis": {},
        "issues": validation["issues"],
        "recommendations": []
    }
    
    # 完整性分析
    for lang_count, term_count in stats["completeness"].items():
        percentage = (term_count / stats["total_terms"]) * 100
        report["completeness_analysis"][f"{lang_count}_languages"] = {
            "count": term_count,
            "percentage": f"{percentage:.1f}%"
        }
    
    # 生成建议
    if validation["issue_count"] > 0:
        missing_count = len([i for i in validation["issues"] if i["type"] == "missing_translation"])
        duplicate_count = len([i for i in validation["issues"] if i["type"] == "duplicate_term"])
        
        if missing_count > 0:
            report["recommendations"].append(f"发现 {missing_count} 个术语缺少某些语言的翻译,建议补充完整")
        
        if duplicate_count > 0:
            report["recommendations"].append(f"发现 {duplicate_count} 个重复术语,建议检查并合并")
    else:
        report["recommendations"].append("术语表验证通过,所有术语完整且无重复")
    
    return report


def print_validation_report(report: dict):
    """打印格式化的验证报告"""
    print("\n" + "="*60)
    print("术语表验证报告 (Terminology Validation Report)")
    print("="*60)
    
    print("\n【摘要】")
    print(f"  总术语数: {report['summary']['total_terms']}")
    print(f"  支持语言: {', '.join(report['summary']['languages'].keys())}")
    for lang, count in report['summary']['languages'].items():
        print(f"    - {lang}: {count} 个术语")
    print(f"  验证状态: {report['summary']['validation_status']}")
    print(f"  问题数量: {report['summary']['issue_count']}")
    
    print("\n【完整性分析】")
    for key, value in report['completeness_analysis'].items():
        print(f"  {key}: {value['count']} 个术语 ({value['percentage']})")
    
    if report['issues']:
        print("\n【问题详情】")
        for idx, issue in enumerate(report['issues'][:10], 1):  # 只显示前10个
            if issue['type'] == 'missing_translation':
                print(f"  {idx}. 缺失翻译:")
                print(f"     术语索引: {issue['term_index']}")
                print(f"     缺失语言: {', '.join(issue['missing_languages'])}")
                print(f"     现有内容: {issue['term']}")
            elif issue['type'] == 'duplicate_term':
                print(f"  {idx}. 重复术语:")
                print(f"     语言: {issue['language']}")
                print(f"     术语: {issue['term']}")
                print(f"     出现位置: {issue['indices']}")
        
        if len(report['issues']) > 10:
            print(f"  ... 还有 {len(report['issues']) - 10} 个问题未显示")
    
    if report['recommendations']:
        print("\n【建议】")
        for idx, rec in enumerate(report['recommendations'], 1):
            print(f"  {idx}. {rec}")
    
    print("\n" + "="*60)


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='术语表验证工具')
    parser.add_argument('file', nargs='?', default=DEFAULT_RESOURCE_PATH,
                        help='术语表文件路径 (默认: resources/Hair Inspira.md)')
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
    
    # 生成验证报告
    report = generate_validation_report(extractor)
    
    # 输出报告
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_validation_report(report)
    
    # 返回状态码
    sys.exit(0 if report['summary']['validation_status'] == "通过" else 1)


if __name__ == "__main__":
    main()
