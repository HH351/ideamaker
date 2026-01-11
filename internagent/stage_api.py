import os
import os.path as osp
import sys
import json
import shutil
from datetime import datetime
from typing import Dict, Any, List

from internagent.mas.interface import InternAgentInterface
from internagent.experiments_utils_aider import perform_experiments as perform_experiments_aider

from internagent.vis import visualize_hypotheses


# ============================================================================
# Idea Generation Config
# ============================================================================
class IdeaGenerator:
    """Handles idea generation using MAS"""
    
    def __init__(self, args, logger):
        self.args = args
        self.logger = logger
        self.interface = InternAgentInterface(args.config, work_dir=args.task_dir, task_name=args.task_name, logger=logger)
        self.session_id = None
        self.status = None
        self.current_ideas = None  # Store current ideas when awaiting feedback
    
    async def load_task(self):
        """Load task and create MAS session"""
        self.logger.info(f"Creating research session for: {self.args.task_dir}")
        
        await self.interface.startup()
        
        task_desc_path = osp.join(self.args.task_dir, "prompt.json")
        if not osp.exists(task_desc_path):
            raise FileNotFoundError(f"Task description not found: {task_desc_path}")
        
        with open(task_desc_path, "r", encoding="utf-8") as f:
            params = json.load(f)
        
        goal = params.get('task_description')
        domain = params.get('domain')
        background = params.get('background', "")
        constraints = params.get('constraints', [])
        
        if not goal or not domain:
            raise ValueError("Task description and domain are required")
        
        self.session_id = await self.interface.create_session(
            goal_description=goal,
            domain=domain,
            background=background,
            ref_code_path=self.args.ref_code_path,
            constraints=constraints
        )
        
        self.logger.info(f"Session created: {self.session_id}")
    
    async def get_current_ideas(self):
        """Get current ideas from the session"""
        if self.session_id is None:
            raise ValueError("No active session")
        
        try:
            # Get all ideas from current session
            ideas = await self.interface.get_all_ideas(self.session_id, limit=1)
            return ideas
        except Exception as e:
            self.logger.error(f"Error getting current ideas: {str(e)}")
            return []
    
    # async def add_user_feedback(self, feedback: Dict[str, Any]):
    #     """Add user feedback to the session"""
    #     if self.session_id is None:
    #         raise ValueError("No active session")
        
    #     self.logger.info(f"Adding user feedback to session {self.session_id}")
    #     await self.interface.add_feedback(self.session_id, feedback, 0)
    #     self.logger.info("User feedback added successfully")
    
    # async def check_session_status(self):
    #     """Check current session status and return appropriate result"""
    #     if self.session_id is None:
    #         raise ValueError("No active session")
        
    #     full_status = await self.interface.get_session_status(self.session_id)
    #     self.status = full_status['state']
    #     iterations = full_status['iterations_completed']
        
    #     if self.status == "awaiting_feedback":
    #         self.current_ideas = await self.get_current_ideas()
    #         return {
    #             'status': 'awaiting_feedback',
    #             'session_id': self.session_id,
    #             'ideas': self.current_ideas,
    #             'iterations': iterations
    #         }
    #     elif self.status == "completed":
    #         return 'completed'
    #     elif self.status == "error":
    #         raise RuntimeError("Error in MAS session")
        
    #     return 'running'
    """
    # async def get_final_results(self):
    #     Get final results when session is completed
    #     top_ideas = await self.interface.get_top_ideas(self.session_id)
    #     current_ideas = ""
    #     current_ideas += "Baseline Summary:\n"
    #     current_ideas += f"- {top_ideas[0]['baseline_summary']}\n\n"
    #     current_ideas += "Generated Ideas:\n"
    #     current_ideas += f"- {top_ideas[0]['text']}\n\n"
    #     current_ideas += "Rationale for Ideas:\n"
    #     current_ideas += f"- {top_ideas[0]['rationale']}\n\n"
    #     if top_ideas[0].get("evidence"):
    #         current_ideas += "References papers:\n"
    #         for ref in top_ideas[0]["evidence"]:
    #             current_ideas += f"Title: {ref['title']}  Year: {ref['year']}  Authors: {ref['authors']}  Url: {ref['url']}  Doi: {ref['doi']}\n\n"
                
    #     self.logger.info(f"Retrieved {len(top_ideas)} top ideas")
        
    #     # Save visualization
    #     session_json = osp.join(os.getcwd(), "InternAgent", "results", "AutoAnything", self.args.task_name, self.args.task_name, f"traj_{self.session_id}.json")
    #     vis_output = osp.join(
    #         os.getcwd(), "InternAgent", "results", "AutoAnything", self.args.task_name, self.args.task_name,
    #         f"{self.args.task_name}_ideas_{self.session_id}.pdf"
    #     )
    #     visualize_hypotheses(session_json, vis_output)
    #     self.logger.info(f"Visualization saved: {vis_output}")
        
    #     return current_ideas
    """
    async def generate_ideas(self):
        """Run MAS to generate ideas
        如果没有 session，先 await self.load_task() 创建 session
        启动 MAS 系统（multi-agent system）
        进入循环，不断检查 session 状态
        如果状态为 awaiting_feedback，获取当前 ideas，返回给前端，等待用户反馈
        如果状态为 completed，流程结束，返回最终结果
        其它状态则继续推进 session（self.interface.run_session）
        """
        if self.session_id is None:
            await self.load_task()
        
        await self.interface.startup()
        
        async def status_callback(session_id, old_state, new_state):
            # Agent transition logging is handled by OrchestrationAgent
            pass
        
        while self.status != "completed":
            try:
                full_status = await self.interface.get_session_status(self.session_id)
                self.status = full_status['state']
                iterations = full_status['iterations_completed']
                # self.status = "awaiting_feedback"
                # iterations = 1  # 模拟第一次迭代
                
                if self.status == "awaiting_feedback":
                    # Get current ideas and return for user feedback
                    self.logger.info("Session is awaiting feedback, pausing execution")
                    self.current_ideas = await self.get_current_ideas()
                    # self.current_ideas = ["Idea 1"]  # For testing purposes
                    current_ideas = ""
                    current_ideas += "Baseline Summary:\n"
                    current_ideas += f"- {self.current_ideas[0]['baseline_summary']}\n\n"
                    current_ideas += "Generated Ideas:\n"
                    current_ideas += f"- {self.current_ideas[0]['text']}\n\n"
                    current_ideas += "Rationale for Ideas:\n"
                    current_ideas += f"- {self.current_ideas[0]['rationale']}\n\n"
                    if self.current_ideas[0].get("evidence"):
                        current_ideas += "References papers:\n"
                        for ref in self.current_ideas[0]["evidence"]:
                            current_ideas += f"Title: {ref['title']}  Year: {ref['year']}  Authors: {ref['authors']}  Url: {ref['url']}  Doi: {ref['doi']}\n\n"

                    return {
                        'status': 'awaiting_feedback',
                        'session_id': self.session_id,
                        'ideas': current_ideas,
                        'iterations': iterations
                    }
                
                elif self.status == "completed":
                    self.logger.info("Idea generation completed")
                    break
                
                elif self.status == "error":
                    raise RuntimeError("Error in MAS session")
                
                self.logger.info(f"Running session {self.session_id}, iteration {iterations}")
                self.status = await self.interface.run_session(
                    self.session_id,
                    status_callback=status_callback
                )
                
            except Exception as e:
                self.logger.error(f"Error in session: {str(e)}")
                raise
        
        # Session completed
        return await self._finalize_session()

