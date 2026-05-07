# 依赖问题修复指南

## 问题诊断

发现系统同时安装了两个版本的 TensorFlow：
- `tensorflow_intel` 2.18.0
- `tensorflow_cpu` 2.20.0

这导致了 protobuf 导入冲突：
```
ImportError: cannot import name 'runtime_version' from 'google.protobuf'
```

## 解决方案

### 方案 1: 升级 protobuf（推荐）

```bash
pip install --upgrade protobuf>=5.28.0
```

这将升级 protobuf 到与 TensorFlow 2.20 兼容的版本。

### 方案 2: 清理并重新安装 TensorFlow

```bash
# 卸载所有 TensorFlow 版本
pip uninstall tensorflow tensorflow_intel tensorflow_cpu -y

# 重新安装单一版本
pip install tensorflow-cpu==2.20.0

# 确保 protobuf 版本兼容
pip install protobuf>=5.28.0
```

### 方案 3: 使用环境变量禁用 TensorFlow（临时方案）

如果您不需要 TensorFlow 的功能，可以设置环境变量：

```bash
# Windows PowerShell
$env:TF_CPP_MIN_LOG_LEVEL = "3"
$env:PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION = "python"

# 或者在代码中设置
import os
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
os.environ['PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION'] = 'python'
```

### 方案 4: 修改 requirements.txt（长期方案）

更新 `requirements.txt` 文件，指定兼容的版本：

```txt
# 机器学习框架
torch>=2.0.0
transformers>=4.30.0
sentence-transformers>=2.2.0

# TensorFlow（选择一个）
tensorflow-cpu>=2.20.0  # 或 tensorflow>=2.20.0

# Protobuf
protobuf>=5.28.0

# 其他依赖...
```

## 推荐执行步骤

1. **首先尝试方案 1**（最简单）：
   ```bash
   pip install --upgrade protobuf>=5.28.0
   ```

2. **如果方案 1 不起作用，使用方案 2**：
   ```bash
   pip uninstall tensorflow tensorflow_intel tensorflow_cpu -y
   pip install tensorflow-cpu==2.20.0
   pip install protobuf>=5.28.0
   ```

3. **验证修复**：
   ```bash
   # 测试导入
   python -c "from sentence_transformers import SentenceTransformer; print('Success!')"
   
   # 运行测试
   pytest tests/test_feature_extractor_unit.py -v
   
   # 运行示例
   python examples/feature_extraction_example.py
   ```

## 注意事项

- 升级 protobuf 可能影响其他依赖 protobuf 的包
- 建议在虚拟环境中进行修复
- 修复后需要重新运行所有测试以确保兼容性

## 验证清单

修复后，请验证以下内容：

- [ ] 可以成功导入 `sentence_transformers`
- [ ] 可以成功导入 `src.feature_extractor.extractor`
- [ ] 运行 `pytest tests/test_feature_extractor_unit.py` 全部通过
- [ ] 运行 `python examples/feature_extraction_example.py` 成功
- [ ] 运行完整测试套件 `pytest tests/` 无新增失败
