"""
Task 14.2 - 集成测试运行脚本
运行所有Task 14的集成测试并生成报告
"""

import sys
import subprocess
import time
from pathlib import Path


def run_test_suite(test_file, description):
    """运行单个测试套件"""
    print(f"\n{'='*80}")
    print(f"Running: {description}")
    print(f"File: {test_file}")
    print(f"{'='*80}\n")
    
    start_time = time.time()
    
    result = subprocess.run(
        ["pytest", test_file, "-v", "--tb=short"],
        capture_output=False
    )
    
    elapsed = time.time() - start_time
    
    print(f"\n{'='*80}")
    print(f"Completed: {description}")
    print(f"Time: {elapsed:.2f}s")
    print(f"Status: {'PASSED' if result.returncode == 0 else 'FAILED'}")
    print(f"{'='*80}\n")
    
    return result.returncode == 0


def main():
    """运行所有Task 14测试"""
    print("\n" + "="*80)
    print("Task 14 Integration Test Suite")
    print("API文档和测试 - 集成测试")
    print("="*80)
    
    # 检查测试文件是否存在
    test_dir = Path("tests")
    if not test_dir.exists():
        print("Error: tests directory not found")
        sys.exit(1)
    
    # 定义测试套件
    test_suites = [
        ("test_task_14_e2e.py", "端到端工作流测试 (E2E)"),
        ("test_task_14_concurrency.py", "并发测试 (Concurrency)"),
        ("test_task_14_error_handling.py", "错误处理测试 (Error Handling)"),
        ("test_task_14_performance.py", "性能测试 (Performance)"),
    ]
    
    results = {}
    
    # 运行每个测试套件
    for test_file, description in test_suites:
        test_path = test_dir / test_file
        
        if not test_path.exists():
            print(f"Warning: {test_file} not found, skipping...")
            results[description] = "SKIPPED"
            continue
        
        success = run_test_suite(str(test_path), description)
        results[description] = "PASSED" if success else "FAILED"
    
    # 打印总结
    print("\n" + "="*80)
    print("Test Summary")
    print("="*80)
    
    for description, status in results.items():
        status_symbol = "✓" if status == "PASSED" else "✗" if status == "FAILED" else "○"
        print(f"{status_symbol} {description}: {status}")
    
    print("="*80)
    
    # 计算通过率
    total = len(results)
    passed = sum(1 for status in results.values() if status == "PASSED")
    failed = sum(1 for status in results.values() if status == "FAILED")
    skipped = sum(1 for status in results.values() if status == "SKIPPED")
    
    print(f"\nTotal: {total}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Skipped: {skipped}")
    print(f"Pass Rate: {passed/total*100:.1f}%\n")
    
    # 返回退出码
    if failed > 0:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
