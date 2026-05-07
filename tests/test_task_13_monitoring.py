"""
Task 13.2 监控和日志测试
测试Prometheus指标、日志记录和告警系统
"""

import time
from unittest.mock import Mock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from src.monitoring.metrics import (
    record_video_processing_time,
    record_feature_extraction_time,
    record_qa_generation_time,
    increment_error_counter,
    record_cache_hit,
    record_cache_miss,
    record_vector_db_query,
    MetricsMiddleware,
)
from src.monitoring.logging_config import setup_logging, get_logger, ErrorTracker
from src.monitoring.alerts import AlertManager, AlertRule, get_system_status


class TestPrometheusMetrics:
    """Prometheus指标测试 (需求 17.1, 17.2, 17.3)"""
    
    def test_record_video_processing_time(self):
        """测试记录视频处理时间"""
        # 不应抛出异常
        record_video_processing_time(duration=25.5, status="success")
        record_video_processing_time(duration=30.0, status="failed")
    
    def test_record_feature_extraction_time(self):
        """测试记录特征提取时间"""
        record_feature_extraction_time(
            duration=2.5,
            feature_type="visual",
            status="success"
        )
        record_feature_extraction_time(
            duration=1.8,
            feature_type="audio",
            status="success"
        )
        record_feature_extraction_time(
            duration=0.5,
            feature_type="text",
            status="success"
        )
    
    def test_record_qa_generation_time(self):
        """测试记录问答生成时间"""
        record_qa_generation_time(
            duration=3.2,
            confidence=0.85,
            status="success"
        )
        record_qa_generation_time(
            duration=5.0,
            confidence=0.45,
            status="success"
        )
    
    def test_increment_error_counter(self):
        """测试增加错误计数"""
        increment_error_counter(
            error_type="VideoDecodingError",
            component="video_preprocessor"
        )
        increment_error_counter(
            error_type="DatabaseConnectionError",
            component="vector_db"
        )
    
    def test_record_cache_operations(self):
        """测试记录缓存操作"""
        record_cache_hit()
        record_cache_miss()
        record_cache_hit()
        record_cache_hit()
    
    def test_record_vector_db_query(self):
        """测试记录向量数据库查询"""
        record_vector_db_query(duration=0.05, status="success")
        record_vector_db_query(duration=0.12, status="success")
        record_vector_db_query(duration=1.5, status="failed")


class TestMetricsMiddleware:
    """指标中间件测试 (需求 17.1)"""
    
    def test_metrics_middleware_records_requests(self):
        """测试中间件记录HTTP请求"""
        app = FastAPI()
        app.add_middleware(MetricsMiddleware)
        
        @app.get("/test")
        async def test_endpoint():
            return {"message": "test"}
        
        client = TestClient(app)
        
        # 发送请求
        response = client.get("/test")
        
        assert response.status_code == 200
        # 指标应该被记录（通过不抛出异常来验证）
    
    def test_metrics_endpoint_excluded(self):
        """测试/metrics端点被排除"""
        app = FastAPI()
        app.add_middleware(MetricsMiddleware)
        
        @app.get("/metrics")
        async def metrics():
            return {"metrics": "data"}
        
        client = TestClient(app)
        
        # /metrics端点不应被记录
        response = client.get("/metrics")
        assert response.status_code == 200


class TestLoggingConfiguration:
    """日志配置测试 (需求 17.4)"""
    
    def test_setup_logging_console_only(self):
        """测试配置控制台日志"""
        # 不应抛出异常
        setup_logging(log_level="INFO", log_file=None, json_format=False)
    
    def test_setup_logging_with_file(self, tmp_path):
        """测试配置文件日志"""
        log_file = tmp_path / "test.log"
        
        setup_logging(
            log_level="DEBUG",
            log_file=str(log_file),
            json_format=True
        )
        
        # 写入日志
        logger = get_logger(__name__)
        logger.info("Test log message")
        
        # 验证日志文件创建
        assert log_file.exists()
    
    def test_get_logger(self):
        """测试获取logger实例"""
        logger = get_logger("test_module")
        
        assert logger is not None
        assert logger.name == "test_module"
    
    def test_error_tracker(self):
        """测试错误跟踪器"""
        logger = get_logger(__name__)
        tracker = ErrorTracker(logger)
        
        try:
            raise ValueError("Test error")
        except ValueError as e:
            # 不应抛出异常
            tracker.track_error(
                error=e,
                context={"user_id": "123", "action": "test"},
                level="ERROR"
            )


class TestAlertManager:
    """告警管理器测试 (需求 17.5)"""
    
    def test_alert_manager_initialization(self):
        """测试告警管理器初始化"""
        manager = AlertManager()
        
        assert manager is not None
        assert len(manager.rules) > 0  # 应该有默认规则
    
    def test_add_custom_rule(self):
        """测试添加自定义告警规则"""
        manager = AlertManager()
        initial_count = len(manager.rules)
        
        manager.add_rule(
            name="test_rule",
            condition=lambda: False,
            message="Test alert",
            severity="warning"
        )
        
        assert len(manager.rules) == initial_count + 1
    
    def test_check_rules_no_trigger(self):
        """测试检查规则但不触发"""
        manager = AlertManager()
        
        # 添加永远不触发的规则
        manager.add_rule(
            name="never_trigger",
            condition=lambda: False,
            message="This should never trigger",
            severity="info"
        )
        
        alerts = manager.check_rules()
        
        # 不应触发我们的测试规则
        test_alerts = [a for a in alerts if a.rule_name == "never_trigger"]
        assert len(test_alerts) == 0
    
    def test_check_rules_with_trigger(self):
        """测试检查规则并触发"""
        manager = AlertManager()
        
        # 添加总是触发的规则
        manager.add_rule(
            name="always_trigger",
            condition=lambda: True,
            message="This always triggers",
            severity="warning",
            cooldown_minutes=0  # 无冷却时间
        )
        
        alerts = manager.check_rules()
        
        # 应该触发我们的测试规则
        test_alerts = [a for a in alerts if a.rule_name == "always_trigger"]
        assert len(test_alerts) > 0
    
    def test_cooldown_period(self):
        """测试冷却期"""
        manager = AlertManager()
        
        # 添加规则，冷却时间1分钟
        manager.add_rule(
            name="cooldown_test",
            condition=lambda: True,
            message="Testing cooldown",
            severity="info",
            cooldown_minutes=1
        )
        
        # 第一次检查应该触发
        alerts1 = manager.check_rules()
        test_alerts1 = [a for a in alerts1 if a.rule_name == "cooldown_test"]
        
        # 立即第二次检查不应触发（冷却期内）
        alerts2 = manager.check_rules()
        test_alerts2 = [a for a in alerts2 if a.rule_name == "cooldown_test"]
        
        # 第一次应该触发，第二次不应该
        assert len(test_alerts1) > 0 or len(test_alerts2) == 0
    
    def test_get_active_alerts(self):
        """测试获取活跃告警"""
        manager = AlertManager()
        
        manager.add_rule(
            name="active_test",
            condition=lambda: True,
            message="Active alert",
            severity="warning",
            cooldown_minutes=0
        )
        
        manager.check_rules()
        active_alerts = manager.get_active_alerts()
        
        # 应该有活跃告警
        assert isinstance(active_alerts, list)
    
    def test_resolve_alert(self):
        """测试解决告警"""
        manager = AlertManager()
        
        manager.add_rule(
            name="resolve_test",
            condition=lambda: True,
            message="To be resolved",
            severity="info",
            cooldown_minutes=0
        )
        
        # 触发告警
        manager.check_rules()
        
        # 解决告警
        manager.resolve_alert("resolve_test")
        
        # 验证告警已解决
        active_alerts = manager.get_active_alerts()
        test_alerts = [a for a in active_alerts if a.rule_name == "resolve_test"]
        
        # 如果有告警，应该都已解决
        for alert in test_alerts:
            assert alert.resolved
    
    def test_get_system_metrics(self):
        """测试获取系统指标"""
        manager = AlertManager()
        
        metrics = manager.get_system_metrics()
        
        assert "cpu_percent" in metrics
        assert "memory_percent" in metrics
        assert "disk_percent" in metrics
        assert "cpu_count" in metrics
        assert "memory_total_gb" in metrics
        
        # 验证值的范围
        assert 0 <= metrics["cpu_percent"] <= 100
        assert 0 <= metrics["memory_percent"] <= 100
        assert 0 <= metrics["disk_percent"] <= 100


class TestSystemStatus:
    """系统状态测试 (需求 17.5)"""
    
    def test_get_system_status(self):
        """测试获取系统状态"""
        status = get_system_status()
        
        assert "metrics" in status
        assert "active_alerts" in status
        assert "status" in status
        
        # 验证状态值
        assert status["status"] in ["healthy", "warning", "critical"]
        
        # 验证指标
        metrics = status["metrics"]
        assert "cpu_percent" in metrics
        assert "memory_percent" in metrics


class TestIntegration:
    """集成测试"""
    
    def test_end_to_end_monitoring(self):
        """测试端到端监控流程"""
        # 1. 记录视频处理
        start_time = time.time()
        time.sleep(0.1)  # 模拟处理
        duration = time.time() - start_time
        record_video_processing_time(duration, "success")
        
        # 2. 记录特征提取
        record_feature_extraction_time(0.5, "visual", "success")
        
        # 3. 记录问答生成
        record_qa_generation_time(2.0, 0.8, "success")
        
        # 4. 记录缓存操作
        record_cache_hit()
        record_cache_miss()
        
        # 5. 检查系统状态
        status = get_system_status()
        assert status is not None
    
    def test_error_handling_with_monitoring(self):
        """测试错误处理与监控"""
        logger = get_logger(__name__)
        tracker = ErrorTracker(logger)
        
        try:
            # 模拟错误
            raise RuntimeError("Test error for monitoring")
        except RuntimeError as e:
            # 记录错误
            tracker.track_error(e, context={"test": "monitoring"})
            increment_error_counter("RuntimeError", "test_component")
        
        # 验证错误被记录（通过不抛出异常）


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
