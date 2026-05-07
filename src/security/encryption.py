"""
文件加密模块 - Task 13.1
实现视频文件加密存储 (需求 15.1)
"""

import logging
import os
from pathlib import Path
from typing import Union

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend
import base64

logger = logging.getLogger(__name__)


class FileEncryption:
    """
    文件加密工具类
    使用Fernet对称加密算法
    """
    
    def __init__(self, key: Union[bytes, str, None] = None):
        """
        初始化加密器
        
        Args:
            key: 加密密钥（32字节base64编码）。如果为None，则从环境变量读取
        """
        if key is None:
            # 从环境变量读取密钥
            key = os.getenv("ENCRYPTION_KEY")
            if key is None:
                # 如果没有设置，生成一个新密钥（仅用于开发环境）
                logger.warning(
                    "ENCRYPTION_KEY not set, generating new key. "
                    "This should not happen in production!"
                )
                key = Fernet.generate_key()
        
        if isinstance(key, str):
            key = key.encode()
        
        self.cipher = Fernet(key)
        logger.info("File encryption initialized")
    
    @staticmethod
    def generate_key() -> bytes:
        """
        生成新的加密密钥
        
        Returns:
            32字节的base64编码密钥
        """
        return Fernet.generate_key()
    
    @staticmethod
    def derive_key_from_password(password: str, salt: bytes) -> bytes:
        """
        从密码派生加密密钥
        
        Args:
            password: 密码
            salt: 盐值（至少16字节）
            
        Returns:
            派生的密钥
        """
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
            backend=default_backend()
        )
        key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
        return key
    
    def encrypt_file(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path, None] = None
    ) -> Path:
        """
        加密文件
        
        Args:
            input_path: 输入文件路径
            output_path: 输出文件路径。如果为None，则在原文件名后加.enc
            
        Returns:
            加密后的文件路径
        """
        input_path = Path(input_path)
        
        if output_path is None:
            output_path = input_path.with_suffix(input_path.suffix + ".enc")
        else:
            output_path = Path(output_path)
        
        # 确保输出目录存在
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 读取文件并加密
        with open(input_path, "rb") as f:
            data = f.read()
        
        encrypted_data = self.cipher.encrypt(data)
        
        # 写入加密文件
        with open(output_path, "wb") as f:
            f.write(encrypted_data)
        
        logger.info(f"File encrypted: {input_path} -> {output_path}")
        
        return output_path
    
    def decrypt_file(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path, None] = None
    ) -> Path:
        """
        解密文件
        
        Args:
            input_path: 加密文件路径
            output_path: 输出文件路径。如果为None，则移除.enc后缀
            
        Returns:
            解密后的文件路径
        """
        input_path = Path(input_path)
        
        if output_path is None:
            if input_path.suffix == ".enc":
                output_path = input_path.with_suffix("")
            else:
                output_path = input_path.with_suffix(".dec")
        else:
            output_path = Path(output_path)
        
        # 确保输出目录存在
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 读取加密文件并解密
        with open(input_path, "rb") as f:
            encrypted_data = f.read()
        
        try:
            decrypted_data = self.cipher.decrypt(encrypted_data)
        except Exception as e:
            logger.error(f"Decryption failed: {e}")
            raise ValueError("解密失败：密钥不正确或文件已损坏")
        
        # 写入解密文件
        with open(output_path, "wb") as f:
            f.write(decrypted_data)
        
        logger.info(f"File decrypted: {input_path} -> {output_path}")
        
        return output_path
    
    def encrypt_bytes(self, data: bytes) -> bytes:
        """
        加密字节数据
        
        Args:
            data: 原始数据
            
        Returns:
            加密后的数据
        """
        return self.cipher.encrypt(data)
    
    def decrypt_bytes(self, encrypted_data: bytes) -> bytes:
        """
        解密字节数据
        
        Args:
            encrypted_data: 加密数据
            
        Returns:
            解密后的数据
        """
        return self.cipher.decrypt(encrypted_data)
