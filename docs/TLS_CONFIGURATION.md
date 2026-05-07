# TLS 1.3 配置指南

## 概述

本文档说明如何为多模态视频问答系统配置TLS 1.3加密传输（需求 15.2）。

## 生成SSL证书

### 开发环境（自签名证书）

```bash
# 生成私钥
openssl genrsa -out key.pem 2048

# 生成证书签名请求
openssl req -new -key key.pem -out csr.pem

# 生成自签名证书
openssl x509 -req -days 365 -in csr.pem -signkey key.pem -out cert.pem
```

### 生产环境（Let's Encrypt）

```bash
# 安装certbot
sudo apt-get install certbot

# 获取证书
sudo certbot certonly --standalone -d your-domain.com

# 证书位置
# /etc/letsencrypt/live/your-domain.com/fullchain.pem
# /etc/letsencrypt/live/your-domain.com/privkey.pem
```

## Uvicorn配置

### 方式1：命令行参数

```bash
uvicorn src.main:app \
    --host 0.0.0.0 \
    --port 8443 \
    --ssl-keyfile=./certs/key.pem \
    --ssl-certfile=./certs/cert.pem \
    --ssl-version=TLSv1_3
```

### 方式2：代码配置

在 `src/main.py` 中：

```python
if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "src.main:app",
        host="0.0.0.0",
        port=8443,
        ssl_keyfile="./certs/key.pem",
        ssl_certfile="./certs/cert.pem",
        ssl_version=3,  # TLS 1.3
        workers=4,
    )
```

## Nginx反向代理配置

推荐在生产环境使用Nginx作为反向代理，配置TLS 1.3：

```nginx
server {
    listen 443 ssl http2;
    server_name your-domain.com;

    # TLS 1.3配置
    ssl_protocols TLSv1.3;
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;
    
    # 推荐的加密套件
    ssl_ciphers 'TLS_AES_128_GCM_SHA256:TLS_AES_256_GCM_SHA384:TLS_CHACHA20_POLY1305_SHA256';
    ssl_prefer_server_ciphers off;
    
    # HSTS
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    
    # 其他安全头
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

# HTTP重定向到HTTPS
server {
    listen 80;
    server_name your-domain.com;
    return 301 https://$server_name$request_uri;
}
```

## Docker配置

在 `docker-compose.yml` 中：

```yaml
version: '3.8'

services:
  app:
    build: .
    ports:
      - "8443:8443"
    volumes:
      - ./certs:/app/certs:ro
    environment:
      - SSL_KEYFILE=/app/certs/key.pem
      - SSL_CERTFILE=/app/certs/cert.pem
    command: >
      uvicorn src.main:app
      --host 0.0.0.0
      --port 8443
      --ssl-keyfile=/app/certs/key.pem
      --ssl-certfile=/app/certs/cert.pem
      --ssl-version=TLSv1_3
```

## 验证TLS配置

### 使用OpenSSL测试

```bash
# 测试TLS 1.3连接
openssl s_client -connect your-domain.com:443 -tls1_3

# 查看证书信息
openssl s_client -connect your-domain.com:443 -showcerts
```

### 使用curl测试

```bash
# 测试HTTPS连接
curl -v https://your-domain.com/health

# 指定TLS版本
curl --tlsv1.3 https://your-domain.com/health
```

### 在线工具

- SSL Labs: https://www.ssllabs.com/ssltest/
- 检查TLS配置和安全性评分

## 证书自动续期

### Let's Encrypt自动续期

```bash
# 添加cron任务
sudo crontab -e

# 每天凌晨2点检查并续期
0 2 * * * certbot renew --quiet --post-hook "systemctl reload nginx"
```

## 安全建议

1. **仅使用TLS 1.3**：禁用TLS 1.2及以下版本
2. **使用强加密套件**：优先使用AEAD加密算法
3. **启用HSTS**：强制客户端使用HTTPS
4. **定期更新证书**：设置自动续期
5. **保护私钥**：限制私钥文件权限（600）

```bash
chmod 600 /path/to/key.pem
```

## 故障排查

### 证书过期

```bash
# 检查证书有效期
openssl x509 -in cert.pem -noout -dates

# 手动续期
sudo certbot renew
```

### 连接被拒绝

1. 检查防火墙规则
2. 确认端口正确（443或8443）
3. 验证证书路径
4. 检查Nginx/Uvicorn日志

### 浏览器警告

- 自签名证书会触发警告（开发环境正常）
- 生产环境使用受信任的CA证书
- 确保证书域名与访问域名匹配

## 参考资料

- [TLS 1.3 RFC 8446](https://tools.ietf.org/html/rfc8446)
- [Mozilla SSL Configuration Generator](https://ssl-config.mozilla.org/)
- [Let's Encrypt Documentation](https://letsencrypt.org/docs/)
