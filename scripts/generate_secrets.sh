#!/bin/bash
# ============================================
# 密钥生成脚本
# 用于生成生产环境所需的安全密钥
# ============================================

set -e

echo "==================================="
echo "生成安全密钥"
echo "==================================="

# 生成JWT密钥
echo ""
echo "JWT Secret Key:"
openssl rand -hex 32

# 生成加密密钥 (32字节 base64编码)
echo ""
echo "Encryption Key (Base64):"
openssl rand -base64 32

# 生成数据库密码
echo ""
echo "Database Password:"
openssl rand -base64 24

# 生成Redis密码
echo ""
echo "Redis Password:"
openssl rand -base64 24

# 生成Grafana密码
echo ""
echo "Grafana Admin Password:"
openssl rand -base64 16

echo ""
echo "==================================="
echo "请将这些密钥保存到 .env 文件中"
echo "不要将 .env 文件提交到版本控制系统"
echo "==================================="
