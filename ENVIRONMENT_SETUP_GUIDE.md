# 环境设置和自主测试指南

本指南将帮助你使用已经搭建好的环境进行自主测试。

---

## 📋 当前环境状态

### ✅ 已完成的环境配置

1. **Python环境**: Python 3.12.7 (Anaconda)
2. **已安装的依赖**:
   - ✅ pytest (测试框架)
   - ✅ pydantic (数据验证)
   - ✅ sqlalchemy (ORM)
   - ✅ redis (缓存客户端)
   - ✅ celery (任务队列)
   - ✅ 其他核心依赖 (见 requirements.txt)

3. **项目结构**: 完整的源代码和测试代码
4. **配置文件**: 所有必要的配置文件已就绪
5. **测试数据**: 测试视频和测试数据已准备

### ⚠️ 需要额外配置的服务

以下服务需要在运行完整系统时启动（但单元测试不需要）：

1. **PostgreSQL** - 数据库（可选，单元测试使用Mock）
2. **Redis** - 缓存和任务队列（可选，单元测试使用Mock）
3. **GPU/CUDA** - 深度学习模型（可选，可使用CPU）

---

## 🚀 快速开始测试

### 方法1: 运行快速验证（推荐）

这是最简单的方式，不需要任何额外配置：

```bash
# 运行快速验证脚本
python scripts/quick_task16_verification.py
```

这个脚本会：
- ✅ 运行70个单元测试
- ✅ 检查文档完整性
- ✅ 检查核心模块
- ✅ 生成验证报告

**预期结果**:
```
测试: 70 通过, 0 失败
文档: 8/8 完成
模块: 13/13 实现
配置: 7/7 完成
状态: 通过
```

### 方法2: 运行特定测试

```bash
# 运行数据模型测试
pytest tests/test_models.py -v

# 运行数据库测试
pytest tests/test_database.py -v

# 运行所有单元测试
pytest tests/test_models.py tests/test_task_2_1_validation.py tests/test_database.py -v
```

### 方法3: 运行所有测试（需要更多时间）

```bash
# 运行所有测试（跳过需要外部服务的测试）
pytest tests/ -v --ignore=tests/test_cache_integration.py --ignore=tests/test_cache_unit.py --ignore=tests/test_checkpoint_10_e2e_qa.py --ignore=tests/test_llm_integration.py --ignore=tests/test_qa_api.py
```

---

## 📦 环境检查

### 1. 检查Python环境

```bash
# 检查Python版本
python --version
# 应该显示: Python 3.12.7

# 检查已安装的包
pip list | grep -E "pytest|pydantic|sqlalchemy|redis|celery"
```

### 2. 检查项目结构

```bash
# 查看项目结构
ls -la

# 应该看到:
# - src/          (源代码)
# - tests/        (测试代码)
# - config/       (配置文件)
# - docs/         (文档)
# - scripts/      (工具脚本)
```

### 3. 验证依赖

```bash
# 检查是否缺少依赖
python -c "import pytest, pydantic, sqlalchemy, redis, celery; print('所有核心依赖已安装')"
```

如果提示缺少某个包，运行：

```bash
pip install -r requirements.txt
```

---

## 🧪 测试分类和说明

### 1. 单元测试（不需要外部服务）

这些测试可以直接运行，不需要数据库、Redis等服务：

#### 数据模型测试
```bash
# 测试数据模型定义和验证
pytest tests/test_models.py -v
# 43个测试，测试Video、Question、Answer等模型

pytest tests/test_task_2_1_validation.py -v
# 15个测试，测试数据验证规则
```

#### 数据库测试（使用Mock）
```bash
# 测试数据库操作（使用内存数据库）
pytest tests/test_database.py -v
# 12个测试，测试CRUD操作
```

#### 视频预处理测试（使用Mock）
```bash
# 测试视频预处理逻辑
pytest tests/test_video_preprocessor.py -v
# 11个测试

pytest tests/test_frame_extraction.py -v
# 3个测试

pytest tests/test_audio_subtitle_extraction.py -v
# 17个测试
```

### 2. 集成测试（需要外部服务或模型）

这些测试需要额外的服务或会下载模型：

```bash
# 特征提取测试（会下载CLIP、Whisper等模型）
pytest tests/test_feature_extractor.py -v
# ⚠️ 首次运行会下载模型，需要时间和网络

# 向量数据库测试
pytest tests/test_vector_database.py -v

# 问答处理测试
pytest tests/test_qa_processor_unit.py -v
```

### 3. 端到端测试（需要完整环境）

这些测试需要所有服务运行：

```bash
# 需要Redis、PostgreSQL、模型等
pytest tests/test_checkpoint_10_e2e_qa.py -v
pytest tests/test_qa_api.py -v
```

---

## 🔧 按需配置外部服务

如果你想运行需要外部服务的测试，可以按以下步骤配置：

### 选项1: 使用Docker（推荐）

```bash
# 只启动数据库和Redis（不启动应用）
docker-compose up -d postgres redis

# 检查服务状态
docker-compose ps

# 停止服务
docker-compose down
```

### 选项2: 本地安装

#### PostgreSQL
```bash
# Windows (使用Chocolatey)
choco install postgresql

# 或下载安装包
# https://www.postgresql.org/download/windows/
```

#### Redis
```bash
# Windows (使用Chocolatey)
choco install redis-64

# 或使用WSL
wsl --install
wsl
sudo apt-get install redis-server
redis-server
```

### 选项3: 使用Mock（测试时）

大多数测试已经配置了Mock，不需要真实服务：

```python
# 测试会自动使用Mock
pytest tests/test_database.py -v  # 使用内存数据库
pytest tests/test_cache_unit.py -v  # 使用Mock Redis
```

---

## 📊 测试覆盖率

查看测试覆盖率：

```bash
# 运行测试并生成覆盖率报告
pytest tests/test_models.py tests/test_database.py --cov=src --cov-report=html

# 查看HTML报告
# 打开 htmlcov/index.html
```

---

## 🎯 自主测试场景

### 场景1: 验证数据模型

```bash
# 1. 运行模型测试
pytest tests/test_models.py -v

# 2. 查看测试结果
# 应该看到43个测试全部通过

# 3. 尝试修改模型
# 编辑 src/models/video.py
# 再次运行测试，看看是否能捕获错误
```

### 场景2: 测试数据库操作

```bash
# 1. 运行数据库测试
pytest tests/test_database.py -v

# 2. 查看测试覆盖的操作
# - 创建记录
# - 查询记录
# - 更新记录
# - 删除记录

# 3. 尝试添加新的测试
# 编辑 tests/test_database.py
# 添加自己的测试用例
```

### 场景3: 测试视频处理

```bash
# 1. 创建测试视频
python scripts/create_test_video.py

# 2. 运行视频处理测试
pytest tests/test_video_preprocessor.py -v

# 3. 查看生成的测试数据
ls data/videos/
```

### 场景4: 端到端测试流程

```bash
# 1. 启动必要的服务
docker-compose up -d postgres redis

# 2. 运行端到端测试
pytest tests/test_checkpoint_4_verification.py -v

# 3. 查看测试日志
cat logs/app.log
```

---

## 🐛 调试技巧

### 1. 运行单个测试

```bash
# 运行特定的测试函数
pytest tests/test_models.py::TestVideoModels::test_video_valid -v

# 显示print输出
pytest tests/test_models.py -v -s

# 在失败时进入调试器
pytest tests/test_models.py -v --pdb
```

### 2. 查看详细输出

```bash
# 显示完整的错误信息
pytest tests/test_models.py -v --tb=long

# 显示所有print语句
pytest tests/test_models.py -v -s --capture=no
```

### 3. 只运行失败的测试

```bash
# 第一次运行
pytest tests/test_models.py -v

# 只重新运行失败的测试
pytest tests/test_models.py -v --lf
```

---

## 📝 添加自己的测试

### 1. 创建新的测试文件

```python
# tests/test_my_feature.py
import pytest
from src.models.video import Video

def test_my_feature():
    """测试我的功能"""
    video = Video(
        filename="test.mp4",
        duration=60.0,
        resolution={"width": 1920, "height": 1080}
    )
    assert video.filename == "test.mp4"
    assert video.duration == 60.0

# 运行测试
# pytest tests/test_my_feature.py -v
```

### 2. 使用Fixtures

```python
# tests/conftest.py (如果不存在则创建)
import pytest
from src.models.video import Video

@pytest.fixture
def sample_video():
    """创建示例视频"""
    return Video(
        filename="test.mp4",
        duration=60.0,
        resolution={"width": 1920, "height": 1080}
    )

# tests/test_my_feature.py
def test_with_fixture(sample_video):
    """使用fixture的测试"""
    assert sample_video.filename == "test.mp4"
```

---

## 🔍 常见问题

### Q1: 测试运行很慢怎么办？

**A**: 使用快速测试脚本，跳过需要下载模型的测试：

```bash
python scripts/quick_task16_verification.py
```

### Q2: 提示缺少某个包怎么办？

**A**: 安装缺失的包：

```bash
pip install <package-name>

# 或重新安装所有依赖
pip install -r requirements.txt
```

### Q3: 如何跳过某些测试？

**A**: 使用pytest的标记功能：

```bash
# 跳过慢速测试
pytest tests/ -v -m "not slow"

# 跳过需要GPU的测试
pytest tests/ -v -m "not gpu"
```

### Q4: 如何查看测试覆盖了哪些代码？

**A**: 使用覆盖率报告：

```bash
pytest tests/test_models.py --cov=src/models --cov-report=term-missing
```

---

## 📚 推荐的测试顺序

### 第一步: 基础测试（5分钟）

```bash
# 1. 快速验证
python scripts/quick_task16_verification.py

# 2. 数据模型测试
pytest tests/test_models.py -v
```

### 第二步: 核心功能测试（10分钟）

```bash
# 3. 数据库测试
pytest tests/test_database.py -v

# 4. 数据验证测试
pytest tests/test_task_2_1_validation.py -v
```

### 第三步: 高级功能测试（需要更多时间）

```bash
# 5. 视频处理测试
pytest tests/test_video_preprocessor.py -v

# 6. 特征提取测试（会下载模型）
pytest tests/test_feature_extractor.py -v
```

---

## 🎓 学习资源

### 测试相关
- pytest文档: https://docs.pytest.org/
- 测试最佳实践: `docs/TESTING_GUIDE.md`

### 项目相关
- API文档: `docs/API_GUIDE.md`
- 部署指南: `docs/DEPLOYMENT_GUIDE.md`
- 故障排除: `docs/TROUBLESHOOTING.md`

---

## ✅ 验证清单

完成以下步骤，确认环境可用：

- [ ] Python版本正确 (3.12.7)
- [ ] 核心依赖已安装 (pytest, pydantic, sqlalchemy)
- [ ] 快速验证脚本运行成功
- [ ] 数据模型测试通过 (43个测试)
- [ ] 数据库测试通过 (12个测试)
- [ ] 可以运行单个测试
- [ ] 可以查看测试覆盖率

---

## 🎉 总结

你现在可以：

1. ✅ **运行快速验证**: `python scripts/quick_task16_verification.py`
2. ✅ **运行单元测试**: `pytest tests/test_models.py -v`
3. ✅ **查看测试报告**: 查看生成的 `TASK_16_COMPLETION_SUMMARY.md`
4. ✅ **添加自己的测试**: 创建新的测试文件
5. ✅ **调试测试**: 使用 `--pdb` 等选项

所有基础测试都可以在当前环境中运行，不需要额外配置！

如果需要运行完整的集成测试，可以参考 `docs/DEPLOYMENT_GUIDE.md` 配置外部服务。

---

**环境状态**: ✅ 就绪  
**测试状态**: ✅ 70个测试通过  
**文档**: 完整

祝测试愉快！🚀
