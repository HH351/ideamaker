"""
InternAgent 接口

该模块实现了 InternAgent 系统的主要接口。
InternAgentInterface 管理系统生命周期、会话协调，并提供研究工作流交互的干净 API。
"""

import json
import logging
import os
from datetime import datetime
from typing import Dict, Any, Optional, Callable, List

from .models.model_factory import ModelFactory
from .agents.agent_factory import AgentFactory
from .memory.memory_manager import MemoryManager
from .workflow.orchestration_agent import OrchestrationAgent
from .workflow.data_type import WorkflowState

# logger = logging.getLogger(__name__)


class InternAgentInterface:
    """
    InternAgent 系统的主要接口。

    该类提供用于管理研究工作流系统的高级 API，
    包括会话管理、协调代理、以及系统生命周期管理。
    它作为外部应用程序的主要入口点。
    """

    def __init__(self, config_path: str = None, config: Dict[str, Any] = None, work_dir: str = 'example', task_name: str = None, logger: Optional[logging.Logger] = None):
        """
        初始化 InternAgent 接口。

        参数：
            config_path: 配置文件的路径
            config: 配置字典（优先于 config_path）
            work_dir: 系统的工作目录
            task_name: 任务名称（来自 --task 参数）
        """
        self.work_dir = work_dir
        self.task_name = task_name or "DefaultTask"
        self.logger = logger or logging.getLogger(__name__)
        self.config = self._load_config(config_path, config)
        self.config['config_path'] = config_path
        self.config['work_dir'] = self.work_dir
        self.config['task_name'] = self.task_name
        

        # 核心组件
        self.model_factory = ModelFactory()
        self.memory_manager = self._init_memory_manager()
        self.agent_factory = AgentFactory()

        # 创建专用代理
        self.agents = self.agent_factory.create_all_agents(
            config=self.config,
            model_factory=self.model_factory
        )

        # 初始化协调代理
        self.orchestration_agent = self._init_orchestration_agent()

        # 会话跟踪
        self.active_sessions = {}

        # 系统状态
        self.system_ready = False

        logger.info("InternAgent 接口初始化完成")

    async def startup(self) -> None:
        """初始化系统组件并标记为已就绪。"""
        try:
            await self.memory_manager.startup()
            self.system_ready = True
            self.logger.info("InternAgent 系统成功启动")
        except Exception as e:
            self.system_ready = False
            self.logger.error(f"系统启动过程中出现错误: {str(e)}")
            raise

    async def shutdown(self) -> None:
        """清理系统组件并关闭系统。"""
        try:
            if hasattr(self.memory_manager, 'shutdown'):
                await self.memory_manager.shutdown()
            self.system_ready = False
            self.logger.info("InternAgent 系统成功关闭")
        except Exception as e:
            self.logger.error(f"系统关闭过程中出现错误: {str(e)}")
            raise

    async def create_session(self,
                           goal_description: str,
                           domain: str,
                           background: str = "",
                           ref_code_path: str = "",
                           constraints: List[str] = None) -> str:
        """
        创建一个新的研究会话。

        参数：
            goal_description: 研究目标的描述
            domain: 研究所属的科学领域
            background: 背景信息
            ref_code_path: 参考代码路径（可选）
            constraints: 会话的约束条件

        返回：
            创建的会话 ID

        异常：
            RuntimeError: 如果系统尚未准备好
        """
        self._ensure_system_ready()

        session_id = await self.orchestration_agent.create_session(
            goal_description=goal_description,
            domain=domain,
            background=background,
            ref_code_path=ref_code_path,
            constraints=constraints or []
        )

        # 跟踪会话
        self._track_session(session_id, goal_description, domain, ref_code_path)

        self.logger.info(f"创建了会话 {session_id}: {goal_description}")
        return session_id

    async def run_session(self,
                        session_id: str,
                        status_callback: Optional[Callable[[str, str, str], None]] = None) -> Dict[str, Any]:
        """
        执行一个研究会话。

        参数：
            session_id: 要执行的会话 ID
            status_callback: 状态变更通知的可选回调函数
                           签名：(session_id, old_state, new_state) -> None

        返回：
            当前会话状态

        异常：
            RuntimeError: 如果系统尚未准备好
        """
        self._ensure_system_ready()

        # 创建状态变更处理函数
        async def on_state_change(session, old_state, new_state):
            self._update_session_tracking(session_id, new_state.value)

            if status_callback:
                try:
                    await status_callback(session_id, old_state.value, new_state.value)
                except Exception as e:
                    self.logger.error(f"状态回调过程中出现错误: {str(e)}")

        # 执行会话
        await self.orchestration_agent.run_session(
            session_id=session_id,
            on_state_change=on_state_change
        )

        return await self.get_session_status(session_id)

    async def add_feedback(self,
                         session_id: str,
                         feedback: dict,
                         target_idea_ids: List[str] = None,
                         auto_resume: bool = True) -> Dict[str, Any]:
        """
        向会话添加反馈并可选地恢复执行。

        参数：
            session_id: 会话 ID
            feedback: 反馈内容
            target_idea_ids: 反馈适用的特定创意 IDs
            auto_resume: 是否在反馈后自动恢复会话执行

        返回：
            更新后的会话状态

        异常：
            RuntimeError: 如果系统尚未准备好
        """
        self._ensure_system_ready()

        await self.orchestration_agent.add_feedback(
            session_id=session_id,
            feedback=feedback,
            target_idea_ids=target_idea_ids
        )

        self._update_session_tracking(session_id)

        # 如果请求了自动恢复并且会话正在等待反馈，执行恢复
        if auto_resume:
            status = await self.get_session_status(session_id)
            if status.get("state") == WorkflowState.REFLECTING.value:
                await self.resume_session(session_id)

        return await self.get_session_status(session_id)

    async def resume_session(self, session_id: str) -> Dict[str, Any]:
        """
        恢复一个暂停的会话。

        参数：
            session_id: 要恢复的会话 ID

        返回：
            更新后的会话状态

        异常：
            RuntimeError: 如果系统尚未准备好
        """
        self._ensure_system_ready()

        await self.orchestration_agent.run_session(session_id)
        self._update_session_tracking(session_id)

        return await self.get_session_status(session_id)

    async def get_session_status(self, session_id: str) -> Dict[str, Any]:
        """
        获取会话的当前状态。

        参数：
            session_id: 会话 ID

        返回：
            包含会话信息的状态字典

        异常：
            RuntimeError: 如果系统尚未准备好
        """
        self._ensure_system_ready()
        return await self.orchestration_agent.get_session_status(session_id)

    async def get_top_ideas(self,
                               session_id: str,
                               include_all: bool = False) -> List[Dict[str, Any]]:
        """
        获取会话中的顶级创意。

        参数：
            session_id: 会话 ID
            include_all: 是否包含所有迭代中的创意

        返回：
            创意字典的列表

        异常：
            RuntimeError: 如果系统尚未准备好
        """
        self._ensure_system_ready()
        return await self.orchestration_agent.get_top_ideas(
            session_id=session_id,
            include_all=include_all
        )

    async def get_all_ideas(self,
                               session_id: str,
                               limit: int = 20) -> List[Dict[str, Any]]:
        """
        获取会话中的所有创意。

        参数：
            session_id: 会话 ID
            limit: 返回的最大创意数量

        返回：
            创意字典的列表

        异常：
            RuntimeError: 如果系统尚未准备好
        """
        self._ensure_system_ready()
        return await self.orchestration_agent.get_ideas(
            session_id=session_id,
            limit=limit,
            include_all=True
        )

    def list_active_sessions(self) -> List[Dict[str, Any]]:
        """
        获取所有活动会话的列表。

        返回：
            会话信息字典的列表
        """
        return list(self.active_sessions.values())

    def get_system_info(self) -> Dict[str, Any]:
        """
        获取系统信息和状态。

        返回：
            系统信息字典
        """
        return {
            "ready": self.system_ready,
            "work_dir": self.work_dir,
            "active_sessions": len(self.active_sessions),
            "agents_loaded": len(self.agents),
            "config_version": self.config.get("version", "unknown")
        }

    # 私有辅助方法
    def _ensure_system_ready(self) -> None:
        """确保系统已准备好进行操作。"""
        if not self.system_ready:
            raise RuntimeError("系统尚未准备好。请先调用 startup() 方法。")

    def _track_session(self, session_id: str, goal: str, domain: str, ref_code_path: str) -> None:
        """将会话添加到跟踪列表中。"""
        self.active_sessions[session_id] = {
            "id": session_id,
            "goal": goal,
            "domain": domain,
            "ref_code_path": ref_code_path,
            "created_at": datetime.now().isoformat(),
            "last_updated": datetime.now().isoformat(),
            "state": WorkflowState.INITIAL.value
        }

    def _update_session_tracking(self, session_id: str, state: str = None) -> None:
        """更新会话跟踪信息。"""
        if session_id in self.active_sessions:
            self.active_sessions[session_id]["last_updated"] = datetime.now().isoformat()
            if state:
                self.active_sessions[session_id]["state"] = state

    def _init_memory_manager(self) -> MemoryManager:
        """从配置中初始化内存管理器。"""
        from .memory.memory_manager import create_memory_manager
        return create_memory_manager(self.config)

    def _init_orchestration_agent(self) -> OrchestrationAgent:
        """使用所有组件初始化协调代理。"""
        return OrchestrationAgent(
            config=self.config,
            memory_manager=self.memory_manager,
            model_factory=self.model_factory,
            agent_registry=self.agents,
            logger=self.logger
        )

    def _load_config(self, config_path: Optional[str], config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """
        从文件或字典加载配置。

        参数：
            config_path: 配置文件路径
            config: 配置字典

        返回：
            加载的配置字典
        """
        # 如果提供了配置，则直接使用
        if config is not None:
            return config

        # 如果提供了路径并且文件存在，则从文件加载配置
        if config_path and os.path.exists(config_path):
            self.logger.info(f"尝试从 {config_path} 加载配置")
            try:
                if config_path.endswith(('.yaml', '.yml')):
                    import yaml
                    with open(config_path, 'r') as f:
                        config_data = yaml.safe_load(f)
                    self.logger.info(f"成功加载 YAML 配置，键：{list(config_data.keys()) if config_data else '无'}")
                    return config_data
                else:
                    with open(config_path, 'r') as f:
                        config_data = json.load(f)
                    self.logger.info(f"成功加载 JSON 配置，键：{list(config_data.keys()) if config_data else '无'}")
                    return config_data
            except Exception as e:
                self.logger.warning(f"加载 {config_path} 配置时出错: {str(e)}")
        elif config_path:
            self.logger.warning(f"提供的配置路径不存在: {config_path}")
        else:
            self.logger.info("未提供配置路径")

        # 加载默认配置
        default_config_path = os.path.join(os.path.dirname(__file__), "..", "..", "config", "default.yaml")
        default_config_path = os.path.abspath(default_config_path)
        self.logger.info(f"从默认配置路径加载配置: {default_config_path}")

        try:
            import yaml
            with open(default_config_path, 'r') as f:
                config_data = yaml.safe_load(f)
            self.logger.info(f"成功加载默认配置，键：{list(config_data.keys()) if config_data else '无'}")
            return config_data
        except Exception as e:
            self.logger.error(f"从 {default_config_path} 加载默认配置时出错: {str(e)}")
            raise RuntimeError(f"无法加载默认配置: {str(e)}")
