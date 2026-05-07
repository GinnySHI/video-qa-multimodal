# 测试指南

## 概述

本文档说明多模态视频问答系统的测试策略、测试用例和测试执行方法。

## 测试层次

### 1. 单元测试

测试单个函数和类的功能。

**位置**: `tests/test_*.py`

**覆盖范围**:
- 视频预处理模块
- 特征提取模块
- 向量数据库模块
- 问答处理模块
- 工具函数

**运行方法**:
```bash
pytest tests/test_video_preprocessor.py -v
pytest tests/test_feature_extractor.py -v
pytest tests/test_vector_database.py -v
```

### 2. 集成测试

测试多个模块协同工作。

**位置**: `tests/test_task_*_integration.py`

**覆盖范围**:
- 端到端工作流（上传→处理→问答）
- 多用户并发场景
- 错误处理和恢复
- 性能指标验证

**运行方法**:
```bash
# 运行所有集成测试
pytest tests/test_task_14_*.py -v

# 运行特定测试套件
pytest tests/test_task_14_e2e.py -v
pytest tests/test_task_14_concurrency.py -v
pytest tests/test_task_14_error_handling.py -v
pytest tests/test_task_14_performance.py -v
```

### 3. 端到端测试

测试完整的用户场景。

**测试场景**:
1. 用户上传视频
2. 系统处理视频
3. 用户提交问题
4. 系统返回答案

## Task 14 集成测试

### 14.1 端到端测试 (test_task_14_e2e.py)

**测试用例**:

1. **完整工作流测试**
   - 验证: 上传→处理→问答完整流程
   - 需求: 11.1, 11.2, 11.3

2. **多问题测试**
   - 验证: 同一视频的多个问题
   - 需求: 19.1, 19.2 (缓存)

3. **级联删除测试**
   - 验证: 视频删除清除所有相关数据
   - 需求: 19.3

**运行**:
```bash
pytest tests/test_task_14_e2e.py -v
```


### 14.2 并发测试 (test_task_14_concurrency.py)

**测试用例**:

1. **并发视频上传**
   - 验证: 10个视频同时上传
   - 需求: 11.1

2. **并发问答请求**
   - 验证: 100个并发问答请求
   - 需求: 11.2

3. **混合并发操作**
   - 验证: 上传、查询、问答同时进行
   - 需求: 11.4 (数据隔离)

4. **数据隔离测试**
   - 验证: 不同视频数据不混淆
   - 需求: 11.4

**运行**:
```bash
pytest tests/test_task_14_concurrency.py -v
```

### 14.3 错误处理测试 (test_task_14_error_handling.py)

**测试用例**:

1. **不支持的视频格式**
   - 验证: 返回400错误和清晰消息
   - 需求: 1.1, 1.3

2. **文件过大**
   - 验证: 拒绝超过2GB的文件
   - 需求: 1.2

3. **MIME类型不匹配**
   - 验证: 检测文件类型伪造
   - 需求: 16.1

4. **视频不存在**
   - 验证: 返回404错误
   - 需求: 18.4

5. **问题长度验证**
   - 验证: 拒绝过短或过长的问题
   - 需求: 7.1

6. **空问题**
   - 验证: 拒绝空或仅空白的问题
   - 需求: 7.2

7. **格式错误的请求**
   - 验证: 验证请求参数

8. **错误响应结构**
   - 验证: 所有错误响应格式一致

**运行**:
```bash
pytest tests/test_task_14_error_handling.py -v
```

### 14.4 性能测试 (test_task_14_performance.py)

**测试用例**:

1. **问答响应时间P95**
   - 验证: P95延迟 < 5秒
   - 需求: 12.3

2. **问答吞吐量**
   - 验证: QPS达到合理水平
   - 需求: 11.2

3. **缓存性能**
   - 验证: 缓存命中时响应更快
   - 需求: 19.1, 19.4

4. **视频处理时间**
   - 验证: 1分钟视频 < 30秒（GPU）
   - 需求: 12.1

5. **并发性能**
   - 验证: 并发不显著降低性能
   - 需求: 11.2

**运行**:
```bash
pytest tests/test_task_14_performance.py -v
```

## 运行所有测试

### 使用测试脚本

```bash
python tests/run_task_14_tests.py
```

这将运行所有Task 14测试并生成汇总报告。

### 使用pytest

```bash
# 运行所有Task 14测试
pytest tests/test_task_14_*.py -v

# 生成HTML报告
pytest tests/test_task_14_*.py --html=report.html --self-contained-html

# 生成覆盖率报告
pytest tests/test_task_14_*.py --cov=src --cov-report=html
```

## 测试数据准备

### 测试视频

测试需要一个测试视频文件：

**位置**: `tests/data/test_video.mp4`

**要求**:
- 格式: MP4
- 时长: 10-60秒
- 分辨率: 720p或更高
- 包含音频（可选）

**创建测试视频**:
```bash
python scripts/create_test_video.py
```

### 测试数据库

测试使用独立的测试数据库，不会影响生产数据。

**配置**: 在 `.env.test` 中设置:
```
DATABASE_URL=sqlite:///./test.db
```

## 性能基准

### 目标指标

| 指标 | 目标值 | 需求 |
|------|--------|------|
| 视频处理时间 | 1分钟视频 < 30秒 (GPU) | 12.1 |
| 向量检索延迟 | < 100ms (100万向量) | 12.2 |
| 问答P95延迟 | < 5秒 | 12.3 |
| 并发视频处理 | ≥ 10 | 11.1 |
| 并发问答请求 | ≥ 100 | 11.2 |
| 向量检索QPS | ≥ 1000 | 11.3 |
| 缓存命中率 | > 30% | 19.4 |

### 实际测试结果

运行性能测试后，结果将显示在测试输出中：

```
✓ QA Response Time Test:
  Requests: 20
  Average: 2.345s
  Median: 2.123s
  P95: 4.567s
  Min: 1.234s
  Max: 5.678s
```


## 持续集成

### GitHub Actions

在 `.github/workflows/test.yml` 中配置CI：

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v2
    
    - name: Set up Python
      uses: actions/setup-python@v2
      with:
        python-version: '3.10'
    
    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        pip install pytest pytest-cov
    
    - name: Run unit tests
      run: pytest tests/ -v --ignore=tests/test_task_14_*.py
    
    - name: Run integration tests
      run: pytest tests/test_task_14_*.py -v
    
    - name: Generate coverage report
      run: pytest --cov=src --cov-report=xml
    
    - name: Upload coverage
      uses: codecov/codecov-action@v2
```

## 故障排查

### 常见问题

#### 1. 测试视频不存在

**错误**: `Test video not found`

**解决**:
```bash
python scripts/create_test_video.py
```

#### 2. 数据库连接失败

**错误**: `Database connection failed`

**解决**:
- 检查数据库配置
- 确保数据库服务运行
- 运行数据库迁移: `alembic upgrade head`

#### 3. Redis连接失败

**错误**: `Redis connection failed`

**解决**:
- 启动Redis服务: `redis-server`
- 检查Redis配置
- 或禁用缓存测试

#### 4. 向量数据库初始化失败

**错误**: `Vector database initialization failed`

**解决**:
- 检查FAISS安装
- 确保有足够的内存
- 清理旧的索引文件

#### 5. 性能测试超时

**错误**: `Test timeout`

**解决**:
- 增加超时时间
- 使用更小的测试数据
- 检查系统资源

### 调试技巧

#### 1. 详细输出

```bash
pytest tests/test_task_14_e2e.py -v -s
```

`-s` 参数显示print输出

#### 2. 只运行失败的测试

```bash
pytest --lf
```

#### 3. 进入调试器

```bash
pytest --pdb
```

在测试失败时自动进入pdb调试器

#### 4. 查看日志

```bash
tail -f logs/app.log
```

## 测试最佳实践

### 1. 测试隔离

- 每个测试独立运行
- 使用fixtures管理测试数据
- 测试后清理资源

### 2. 测试命名

- 使用描述性名称
- 遵循 `test_<功能>_<场景>` 格式
- 例如: `test_upload_video_success`

### 3. 断言消息

```python
assert response.status_code == 200, \
    f"Expected 200, got {response.status_code}: {response.text}"
```

### 4. 测试数据

- 使用fixtures创建测试数据
- 避免硬编码
- 使用工厂模式

### 5. 性能测试

- 使用统计指标（平均值、中位数、P95）
- 多次运行取平均
- 考虑预热时间

## 测试覆盖率

### 查看覆盖率

```bash
pytest --cov=src --cov-report=html
open htmlcov/index.html
```

### 覆盖率目标

- 总体覆盖率: > 85%
- 核心模块覆盖率: > 90%
- 关键路径覆盖率: 100%

## 相关文档

- [API使用指南](API_GUIDE.md)
- [错误码文档](ERROR_CODES.md)
- [开发指南](DEVELOPMENT.md)
- [部署指南](DEPLOYMENT.md)
