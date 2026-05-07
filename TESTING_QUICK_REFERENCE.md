# 测试命令速查表

快速参考所有可用的测试命令。

---

## 🚀 一键测试

### 最快速的验证（推荐）

```bash
python scripts/quick_task16_verification.py
```

**运行时间**: ~30秒  
**测试数量**: 70个单元测试  
**需要服务**: 无

---

## 📋 按模块测试

### 数据模型测试

```bash
# 所有数据模型测试 (43个测试)
pytest tests/test_models.py -v

# 数据验证测试 (15个测试)
pytest tests/test_task_2_1_validation.py -v

# 组合运行
pytest tests/test_models.py tests/test_task_2_1_validation.py -v
```

### 数据库测试

```bash
# 数据库CRUD测试 (12个测试)
pytest tests/test_database.py -v

# 显示SQL语句
pytest tests/test_database.py -v -s
```

### 视频处理测试

```bash
# 视频预处理 (11个测试)
pytest tests/test_video_preprocessor.py -v

# 帧提取 (3个测试)
pytest tests/test_frame_extraction.py -v

# 音频和字幕 (17个测试)
pytest tests/test_audio_subtitle_extraction.py -v

# 状态管理
pytest tests/test_task_3_7_status_management.py -v
```

### 特征提取测试

```bash
# ⚠️ 会下载模型，首次运行需要时间
pytest tests/test_feature_extractor.py -v

# 单元测试（不下载模型）
pytest tests/test_feature_extractor_unit.py -v
```

### 向量数据库测试

```bash
# 向量数据库操作
pytest tests/test_vector_database.py -v

# 集成测试
pytest tests/test_vector_db_integration.py -v
```

### 问答模块测试

```bash
# 问答处理单元测试
pytest tests/test_qa_processor_unit.py -v
```

---

## 🎯 按类型测试

### 只运行快速测试

```bash
# 不需要外部服务的测试
pytest tests/test_models.py tests/test_task_2_1_validation.py tests/test_database.py -v
```

### 运行集成测试

```bash
# 需要更多时间的集成测试
pytest tests/test_video_decoding_integration.py -v
pytest tests/test_vector_db_integration.py -v
pytest tests/test_task_3_6_integration.py -v
```

### 运行Checkpoint测试

```bash
# Checkpoint 4 验证
pytest tests/test_checkpoint_4_verification.py -v

# Checkpoint 10 简单验证
pytest tests/test_checkpoint_10_simple.py -v
```

---

## 🔧 测试选项

### 显示详细输出

```bash
# 显示print语句
pytest tests/test_models.py -v -s

# 显示完整错误信息
pytest tests/test_models.py -v --tb=long

# 显示最短错误信息
pytest tests/test_models.py -v --tb=short
```

### 控制测试执行

```bash
# 遇到第一个失败就停止
pytest tests/test_models.py -v -x

# 最多失败5次后停止
pytest tests/test_models.py -v --maxfail=5

# 只运行失败的测试
pytest tests/test_models.py -v --lf

# 先运行失败的，再运行其他的
pytest tests/test_models.py -v --ff
```

### 运行特定测试

```bash
# 运行特定的测试类
pytest tests/test_models.py::TestVideoModels -v

# 运行特定的测试函数
pytest tests/test_models.py::TestVideoModels::test_video_valid -v

# 运行名称匹配的测试
pytest tests/test_models.py -v -k "video"
```

### 调试选项

```bash
# 失败时进入调试器
pytest tests/test_models.py -v --pdb

# 每个测试前进入调试器
pytest tests/test_models.py -v --trace

# 显示局部变量
pytest tests/test_models.py -v -l
```

---

## 📊 测试覆盖率

### 生成覆盖率报告

```bash
# 终端显示覆盖率
pytest tests/test_models.py --cov=src/models

# 显示缺失的行
pytest tests/test_models.py --cov=src/models --cov-report=term-missing

# 生成HTML报告
pytest tests/test_models.py --cov=src/models --cov-report=html

# 查看HTML报告
# 打开 htmlcov/index.html
```

### 覆盖率选项

```bash
# 只显示特定模块的覆盖率
pytest tests/ --cov=src/models --cov=src/database

# 设置最低覆盖率要求
pytest tests/ --cov=src --cov-fail-under=80
```

---

## 🎨 输出格式

### 简洁输出

```bash
# 安静模式
pytest tests/test_models.py -q

# 只显示失败
pytest tests/test_models.py -v --tb=no
```

### 详细输出

```bash
# 详细模式
pytest tests/test_models.py -v

# 超详细模式
pytest tests/test_models.py -vv

# 显示所有输出
pytest tests/test_models.py -v -s --capture=no
```

---

## 🏃 性能测试

### 显示最慢的测试

```bash
# 显示最慢的10个测试
pytest tests/ -v --durations=10

# 显示所有测试的时间
pytest tests/ -v --durations=0
```

### 并行运行测试

```bash
# 安装pytest-xdist
pip install pytest-xdist

# 使用4个进程并行运行
pytest tests/ -v -n 4

# 自动检测CPU核心数
pytest tests/ -v -n auto
```

---

## 📦 批量测试命令

### 测试套件1: 核心功能（快速）

```bash
pytest tests/test_models.py tests/test_task_2_1_validation.py tests/test_database.py -v
```

**时间**: ~5秒  
**测试**: 70个

### 测试套件2: 视频处理

```bash
pytest tests/test_video_preprocessor.py tests/test_frame_extraction.py tests/test_audio_subtitle_extraction.py -v
```

**时间**: ~10秒  
**测试**: 31个

### 测试套件3: 所有单元测试

```bash
pytest tests/ -v \
  --ignore=tests/test_cache_integration.py \
  --ignore=tests/test_cache_unit.py \
  --ignore=tests/test_checkpoint_10_e2e_qa.py \
  --ignore=tests/test_llm_integration.py \
  --ignore=tests/test_qa_api.py
```

---

## 🔍 查找和过滤

### 按标记运行

```bash
# 运行标记为slow的测试
pytest tests/ -v -m slow

# 跳过标记为slow的测试
pytest tests/ -v -m "not slow"

# 运行多个标记
pytest tests/ -v -m "unit or integration"
```

### 按名称过滤

```bash
# 运行名称包含"video"的测试
pytest tests/ -v -k "video"

# 运行名称包含"video"但不包含"upload"的测试
pytest tests/ -v -k "video and not upload"

# 使用正则表达式
pytest tests/ -v -k "test_video.*valid"
```

---

## 🛠️ 实用组合

### 开发时常用

```bash
# 快速反馈：失败时停止，显示详细信息
pytest tests/test_models.py -v -x --tb=short

# 调试模式：失败时进入调试器
pytest tests/test_models.py -v --pdb -x

# 只运行上次失败的测试
pytest tests/ -v --lf -x
```

### CI/CD常用

```bash
# 生成JUnit XML报告
pytest tests/ -v --junitxml=report.xml

# 生成覆盖率报告
pytest tests/ -v --cov=src --cov-report=xml --cov-report=html

# 严格模式：警告视为错误
pytest tests/ -v --strict-markers
```

---

## 📝 自定义测试

### 创建测试文件

```python
# tests/test_my_feature.py
import pytest

def test_example():
    assert 1 + 1 == 2

class TestMyFeature:
    def test_method(self):
        assert True
```

### 运行自定义测试

```bash
pytest tests/test_my_feature.py -v
```

---

## 🎯 常用场景

### 场景1: 快速验证代码改动

```bash
# 1. 运行相关测试
pytest tests/test_models.py -v -x

# 2. 如果失败，调试
pytest tests/test_models.py -v --pdb -x

# 3. 修复后，只运行失败的测试
pytest tests/test_models.py -v --lf
```

### 场景2: 提交前检查

```bash
# 1. 运行所有快速测试
python scripts/quick_task16_verification.py

# 2. 检查覆盖率
pytest tests/test_models.py tests/test_database.py --cov=src --cov-report=term-missing

# 3. 确认没有失败
echo $?  # 应该输出 0
```

### 场景3: 调试特定问题

```bash
# 1. 运行特定测试，显示所有输出
pytest tests/test_models.py::TestVideoModels::test_video_valid -v -s

# 2. 如果需要，进入调试器
pytest tests/test_models.py::TestVideoModels::test_video_valid -v --pdb

# 3. 查看详细错误
pytest tests/test_models.py::TestVideoModels::test_video_valid -v --tb=long
```

---

## 📚 更多资源

- **pytest文档**: https://docs.pytest.org/
- **测试指南**: `docs/TESTING_GUIDE.md`
- **环境设置**: `ENVIRONMENT_SETUP_GUIDE.md`
- **故障排除**: `docs/TROUBLESHOOTING.md`

---

## 💡 提示

1. **从快速测试开始**: 先运行 `python scripts/quick_task16_verification.py`
2. **使用 `-x` 选项**: 遇到失败立即停止，节省时间
3. **使用 `--lf` 选项**: 只运行上次失败的测试
4. **使用 `-k` 过滤**: 快速运行相关测试
5. **查看覆盖率**: 了解哪些代码被测试了

---

**快速参考**: 保存此文件，随时查阅！
