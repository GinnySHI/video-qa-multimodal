"""
告警规则模块 - Task 13.2
配置资源使用和错误率告警 (需求 17.5)
"""

import logging
import psutil
from typing import Callable, Dict, List, Optional
from dataclasses import dataclass
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


@dataclass
class AlertRule:
    """告警规则"""
    name: str
    condition: Callable[[], bool]
    message: str
    severity: str  # "info", "warning", "critical"
    cooldown_minutes: int = 5  # 冷却时间，避免重复告警


@dataclass
class Alert:
    """告警记录"""
    rule_name: str
    message: str
    severity: str
    timestamp: datetime
    resolved: bool = False


class AlertManager:
    """
    告警管理器
    监控系统资源和错误率，触发告警
    """
    
    def __init__(self):
        """初始化告警管理器"""
        self.rules: List[AlertRule] = []
        self.alerts: List[Alert] = []
        self.last_alert_time: Dict[str, datetime] = {}
        
        # 注册默认告警规则
        self._register_default_rules()
        
        logger.info("Alert manager initialized")
    
    def _register_default_rules(self) -> None:
        """注册默认告警规则"""
        # CPU使用率告警
        self.add_rule(
            name="high_cpu_usage",
            condition=lambda: psutil.cpu_percent(interval=1) > 80,
            message="CPU使用率超过80%",
            severity="warning",
            cooldown_minutes=5
        )
        
        # 内存使用率告警
        self.add_rule(
            name="high_memory_usage",
            condition=lambda: psutil.virtual_memory().percent > 85,
            message="内存使用率超过85%",
            severity="warning",
            cooldown_minutes=5
        )
        
        # 磁盘使用率告警
        def check_disk_usage():
            try:
                disk_path = 'C:\\' if psutil.WINDOWS else '/'
                return psutil.disk_usage(disk_path).percent > 90
            except Exception:
                return False
        
        self.add_rule(
            name="high_disk_usage",
            condition=check_disk_usage,
            message="磁盘使用率超过90%",
            severity="critical",
            cooldown_minutes=10
        )
    
    def add_rule(
        self,
        name: str,
        condition: Callable[[], bool],
        message: str,
        severity: str = "warning",
        cooldown_minutes: int = 5
    ) -> None:
        """
        添加告警规则
        
        Args:
            name: 规则名称
            condition: 触发条件（返回True时触发告警）
            message: 告警消息
            severity: 严重程度
            cooldown_minutes: 冷却时间（分钟）
        """
        rule = AlertRule(
            name=name,
            condition=condition,
            message=message,
            severity=severity,
            cooldown_minutes=cooldown_minutes
        )
        self.rules.append(rule)
        logger.info(f"Alert rule added: {name}")
    
    def check_rules(self) -> List[Alert]:
        """
        检查所有告警规则
        
        Returns:
            触发的告警列表
        """
        triggered_alerts = []
        
        for rule in self.rules:
            try:
                # 检查冷却时间
                if rule.name in self.last_alert_time:
                    last_time = self.last_alert_time[rule.name]
                    cooldown = timedelta(minutes=rule.cooldown_minutes)
                    if datetime.now() - last_time < cooldown:
                        continue
                
                # 检查条件
                if rule.condition():
                    alert = Alert(
                        rule_name=rule.name,
                        message=rule.message,
                        severity=rule.severity,
                        timestamp=datetime.now()
                    )
                    
                    triggered_alerts.append(alert)
                    self.alerts.append(alert)
                    self.last_alert_time[rule.name] = datetime.now()
                    
                    # 记录告警
                    log_method = getattr(logger, rule.severity)
                    log_method(f"ALERT: {rule.message}")
                    
            except Exception as e:
                logger.error(f"Error checking rule {rule.name}: {e}")
        
        return triggered_alerts
    
    def get_active_alerts(self) -> List[Alert]:
        """
        获取活跃的告警
        
        Returns:
            未解决的告警列表
        """
        return [alert for alert in self.alerts if not alert.resolved]
    
    def resolve_alert(self, rule_name: str) -> None:
        """
        解决告警
        
        Args:
            rule_name: 规则名称
        """
        for alert in self.alerts:
            if alert.rule_name == rule_name and not alert.resolved:
                alert.resolved = True
                logger.info(f"Alert resolved: {rule_name}")
    
    def get_system_metrics(self) -> Dict[str, float]:
        """
        获取系统资源指标
        
        Returns:
            系统指标字典
        """
        try:
            # Windows上使用C:盘，Unix上使用/
            disk_path = 'C:\\' if psutil.WINDOWS else '/'
            disk_percent = psutil.disk_usage(disk_path).percent
        except Exception:
            disk_percent = 0.0
        
        return {
            "cpu_percent": psutil.cpu_percent(interval=1),
            "memory_percent": psutil.virtual_memory().percent,
            "disk_percent": disk_percent,
            "cpu_count": psutil.cpu_count(),
            "memory_total_gb": psutil.virtual_memory().total / (1024**3),
            "memory_available_gb": psutil.virtual_memory().available / (1024**3),
        }


# 全局告警管理器实例
alert_manager = AlertManager()


# 便捷函数

def check_resource_alerts() -> List[Alert]:
    """
    检查资源告警
    
    Returns:
        触发的告警列表
    """
    return alert_manager.check_rules()


def get_system_status() -> Dict[str, any]:
    """
    获取系统状态
    
    Returns:
        系统状态字典
    """
    metrics = alert_manager.get_system_metrics()
    active_alerts = alert_manager.get_active_alerts()
    
    return {
        "metrics": metrics,
        "active_alerts": [
            {
                "rule_name": alert.rule_name,
                "message": alert.message,
                "severity": alert.severity,
                "timestamp": alert.timestamp.isoformat()
            }
            for alert in active_alerts
        ],
        "status": "critical" if any(a.severity == "critical" for a in active_alerts)
                  else "warning" if active_alerts
                  else "healthy"
    }
