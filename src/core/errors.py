"""项目统一异常类型。"""


class OrganizerError(Exception):
    """项目内所有可预期错误的基类。"""


class ConfigError(OrganizerError):
    """配置缺失或格式错误。"""


class ValidationError(OrganizerError):
    """输入、路径或计划校验失败。"""


class PlanningError(OrganizerError):
    """整理计划生成失败。"""


class LLMError(OrganizerError):
    """模型接口调用或响应解析失败。"""


class ExecutionError(OrganizerError):
    """文件移动阶段失败。"""


class UndoError(OrganizerError):
    """撤销阶段失败。"""
