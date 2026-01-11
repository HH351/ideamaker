"""
Workflow Models for InternAgent

该模块包含在整个工作流系统中使用的所有数据模型和枚举，
包括 Idea、Task、WorkflowSessions 和 WorkflowStates。
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Any


class WorkflowState(Enum):
    """工作流状态的枚举类型"""
    INITIAL = "initial"  # 初始状态
    GENERATING = "generating"  # 生成中
    REFLECTING = "reflecting"  # 反思中
    EVOLVING = "evolving"  # 进化中
    METHOD_DEVELOPMENT = "method_development"  # 方法开发中
    REFINING = "refining"  # 精炼中
    RANKING = "ranking"  # 排名中
    AWAITING_FEEDBACK = "awaiting_feedback"  # 等待反馈
    EXTERNAL_DATA = "external_data"  # 外部数据
    COMPLETED = "completed"  # 完成
    ERROR = "error"  # 错误


@dataclass
class Idea:
    """研究创意（前身为假设）的数据类"""
    id: str  # 创意的唯一标识符
    text: str  # 创意的文本内容
    score: float = 0.0  # 创意的评分
    rationale: str = ""  # 创意的理由说明
    baseline_summary: str = ""  # 基准总结
    critiques: List[str] = field(default_factory=list)  # 对创意的批评意见
    evidence: List[Dict[str, Any]] = field(default_factory=list)  # 支持创意的证据
    refine_evidence: List[Dict[str, Any]] = field(default_factory=list)  # 精炼后的证据
    iteration: int = 0  # 迭代次数
    scores: Dict[str, float] = field(default_factory=dict)  # 各种评分指标
    references: List[Dict[str, Any]] = field(default_factory=list)  # 引用的参考文献
    experimental_approach: str = ""  # 实验方法描述
    detailed_ideas: Dict[str, Any] = field(default_factory=dict)  # 详细的创意内容
    method_details: Dict[str, Any] = field(default_factory=dict)  # 方法的详细描述
    method_critiques: List[str] = field(default_factory=list)  # 方法的批评意见
    refined_method_details: Dict[str, Any] = field(default_factory=dict)  # 精炼后的方法描述
    parent_id: Optional[str] = None  # 父创意的 ID（如果有的话）
    generated_at: datetime = field(default_factory=datetime.now)  # 创意生成时间

    def to_dict(self) -> Dict[str, Any]:
        """将创意对象转换为字典表示"""
        return {
            "id": self.id,
            "text": self.text,
            "score": self.score,
            "rationale": self.rationale,
            "baseline_summary": self.baseline_summary,
            "critiques": self.critiques,
            "evidence": self.evidence,
            "refine_evidence": self.refine_evidence,
            "iteration": self.iteration,
            "scores": self.scores,
            "references": self.references,
            "experimental_approach": self.experimental_approach,
            "detailed_ideas": self.detailed_ideas,
            "method_details": self.method_details,
            "refined_method_details": self.refined_method_details,
            "method_critiques": self.method_critiques,
            "parent_id": self.parent_id,
            "generated_at": self.generated_at.isoformat()  # 转换为 ISO 格式的字符串
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Idea':
        """从字典数据创建创意对象"""
        if isinstance(data.get("generated_at"), str):
            data["generated_at"] = datetime.fromisoformat(data["generated_at"])  # 解析时间字符串
        return cls(**data)


@dataclass
class Task:
    """研究任务（前身为研究目标）的数据类"""
    id: str  # 任务的唯一标识符
    description: str  # 任务描述
    domain: str  # 任务所属领域
    constraints: List[str] = field(default_factory=list)  # 任务的约束条件
    background: str = ""  # 任务的背景信息
    ref_code_path: str = ""  # 任务相关的代码路径
    created_at: datetime = field(default_factory=datetime.now)  # 任务创建时间

    def to_dict(self) -> Dict[str, Any]:
        """将任务对象转换为字典表示"""
        return {
            "id": self.id,
            "description": self.description,
            "domain": self.domain,
            "constraints": self.constraints,
            "background": self.background,
            "ref_code_path": self.ref_code_path,
            "created_at": self.created_at.isoformat()  # 转换为 ISO 格式的字符串
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Task':
        """从字典数据创建任务对象"""
        if isinstance(data.get("created_at"), str):
            data["created_at"] = datetime.fromisoformat(data["created_at"])  # 解析时间字符串
        return cls(**data)


@dataclass
class WorkflowSession:
    """工作流会话的数据类"""
    id: str  # 工作流会话的唯一标识符
    task: Task  # 任务对象
    ideas: List[Idea] = field(default_factory=list)  # 相关的创意列表
    iterations_completed: int = 0  # 已完成的迭代次数
    max_iterations: int = 4  # 最大迭代次数
    state: WorkflowState = WorkflowState.INITIAL  # 当前工作流状态
    feedback_history: List[Dict[str, Any]] = field(default_factory=list)  # 反馈历史记录
    top_ideas: List[str] = field(default_factory=list)  # 排名前几的创意 ID 列表
    tool_usage: Dict[str, int] = field(default_factory=dict)  # 工具使用情况统计
    started_at: datetime = field(default_factory=datetime.now)  # 工作流开始时间
    completed_at: Optional[datetime] = None  # 工作流完成时间（可选）
    method_phase: bool = False  # 是否处于方法阶段

    def to_dict(self) -> Dict[str, Any]:
        """将工作流会话对象转换为字典表示"""
        return {
            "id": self.id,
            "task": self.task.to_dict(),  # 任务数据转换
            "ideas": [idea.to_dict() for idea in self.ideas],  # 所有创意数据转换
            "iterations_completed": self.iterations_completed,
            "max_iterations": self.max_iterations,
            "state": self.state.value,  # 当前状态的值
            "feedback_history": self.feedback_history,
            "top_ideas": self.top_ideas,
            "tool_usage": self.tool_usage,
            "started_at": self.started_at.isoformat(),  # 转换为 ISO 格式的时间字符串
            "completed_at": self.completed_at.isoformat() if self.completed_at else None  # 可选完成时间
        }
