"""
FastAPI Server for InternAgent
提供想法生成和实验执行的 API 接口
"""
import os
import os.path as osp
from pathlib import Path
import json
import time
import asyncio
import argparse
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime
from dotenv import load_dotenv
from dataclasses import dataclass, field

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel, Field
import uvicorn
import traceback
from internagent.stage_api import IdeaGenerator


# 加载环境变量
load_dotenv()

# ============================================================================
# 配置和初始化
# ============================================================================
app = FastAPI(
    title="InternAgent API",
    description="API for AI-driven research idea generation and experiment execution",
    version="1.0.0"
)

# 全局任务状态管理
task_status = {}
task_results = {}
idea_generators = {}  # 存储每个任务的 IdeaGenerator 实例

def parse_arguments():
    parser = argparse.ArgumentParser(description="InternAgent API Server")
    parser.add_argument("--host", type=str, default="0.0.0.0", help="Server host")
    parser.add_argument("--port", type=int, default=8089, help="Server port")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload")
    

    # ========================================
    # Task Configuration
    # ========================================
    task_group = parser.add_argument_group('Task Configuration')
    task_group.add_argument(
        "--output_dir",
        type=str,
        default=None,
        help="Results output directory (defaults to results/{task_name})"
    )
    task_group.add_argument(
        "--config",
        type=str,
        default='config/idea_generator_config.yaml',
        help="Path to configuration file"
    )
    
    # ========================================
    # Idea Generation Phase
    # ========================================
    idea_group = parser.add_argument_group('Idea Generation Phase')
    idea_group.add_argument(
        "--idea_path",
        type=str,
        default=None,
        help="Path to existing ideas JSON (used when skip_idea_generation=True)"
    )
    idea_group.add_argument(
        "--offline_feedback",
        type=str,
        default=str(Path(os.getcwd()) / 'InternAgent' / 'config' / 'feedback_global.json'),
        help="Offline feedback file for idea generation"
    )

    return parser.parse_args()


# 日志配置
def setup_logging():
    """Setup logging configuration"""
    log_dir = Path(os.getcwd()) / 'InternAgent' / 'logs'
    os.makedirs(log_dir, exist_ok=True)
    log_file = osp.join(log_dir, f'{datetime.now().strftime("%Y%m%d_%H%M%S")}_internagent_server.log')
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_file)
        ]
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return logging.getLogger("InternAgent-API")
logger = setup_logging()

def get_task_logger(task_id: str):
    """为特定任务创建独立 logger"""
    log_dir = Path(os.getcwd()) / 'InternAgent' / 'logs' / 'tasks'
    os.makedirs(log_dir, exist_ok=True)
    log_file = log_dir / f"{task_id}.log"

    logger = logging.getLogger(f"InternAgent-{task_id}")
    logger.setLevel(logging.INFO)

    # 避免重复添加 handler
    if not logger.handlers:
        file_handler = logging.FileHandler(log_file)
        stream_handler = logging.StreamHandler()
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

        file_handler.setFormatter(formatter)
        stream_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
        logger.addHandler(stream_handler)

    return logger

# ============================================================================
# 请求和响应模型
# ============================================================================
class TaskConfig(BaseModel):
    """任务配置"""
    task_id: Optional[str] = Field(default_factory=lambda: f"task_{int(time.time())}", description="任务ID(可选,默认自动生成)")
    task_description: Optional[str] = Field(None, description="任务描述(一段包含研究领域的prompt)")
    domain: Optional[str] = Field(None, description="研究领域(工作区的title)")
    background: Optional[str] = Field("", description="背景知识(当前文章的摘要/当前工作区多篇文章的摘要)")
    constraints: Optional[List[str]] = Field([], description="约束条件(用户输入：偏理论/偏实验/偏应用等)")
    config_path: str = Field("config/idea_generator_config.yaml", description="配置文件路径")
    output_dir: Optional[str] = Field(None, description="输出目录")
    created_at: datetime = Field(default_factory=datetime.now)

class IdeaGenerationRequest(BaseModel):
    """想法生成请求"""
    task_config: TaskConfig
    existing_ideas_path: Optional[str] = Field(None, description="已有想法文件路径")
    offline_feedback: Optional[str] = Field(None, description="离线反馈文件路径")

class FeedbackRequest(BaseModel):
    """用户反馈请求"""
    task_id: str
    feedback: Dict[str, Any] = Field(..., description="用户反馈内容")


# ============================================================================
# 辅助函数
# ============================================================================
def setup_task_directory(task_config: TaskConfig):
    """
    设置任务目录：
        InternAgent/tasks/{task_id}/{subtask_id}/
    其中 task_id 代表用户，subtask_id 为当前任务唯一标识

    Args:
        task_config: 任务配置对象，必须包含 task_id

    Returns:
        task_dir: 当前任务目录路径
        output_dir: 输出目录
    """
    if not getattr(task_config, "task_id", None):
        raise ValueError("task_config.task_id 必须存在，用作用户ID")
    
    user_dir = Path(os.getcwd()) / "InternAgent" / "results" / "AutoAnything" / task_config.task_id
    os.makedirs(user_dir, exist_ok=True)
    logger.info(f"User (task_id) directory ensured: {user_dir}")

    # 写 prompt.json
    if task_config.task_description and task_config.domain:
        prompt_data = {
            "system": "You are an ambitious PhD student who is looking to publish a paper that will contribute significantly to the field.",
            "task_description": f"Your task is to propose a {task_config.task_description} method. You can refer to advanced {task_config.task_description} information, papers, etc.",
            "domain": task_config.domain,
            "background": task_config.background or "",
            "constraints": task_config.constraints or []
        }
        prompt_path = user_dir / "prompt.json"
        with open(prompt_path, 'w', encoding='utf-8') as f:
            json.dump(prompt_data, f, indent=4, ensure_ascii=False)
        logger.info(f"Created prompt.json at {prompt_path}")

    # 设置输出目录
    output_dir = Path(os.getcwd()) / "InternAgent" / "results" / "AutoAnything" / task_config.task_id
    logger.info(f"Output directory ensured: {output_dir}")
    return str(output_dir)



# # ============================================================================
# # 后台任务函数
# # ============================================================================
# async def run_idea_generation_task(request: IdeaGenerationRequest):
#     """后台执行想法生成"""
#     try:
#         task_id = request.task_config.task_id
#         task_status[task_id] = {
#             'status': 'running',
#             'current_progress': 'Setting up task...',
#             'start_time': datetime.now().isoformat()
#         }
        
#         # 设置任务目录
#         output_dir = setup_task_directory(request.task_config)
        
#         # 创建 IdeaGenerator 实例
#         @dataclass
#         class Args:
#             config: str = request.task_config.config_path
#             task_dir: str = output_dir
#             task_name: str = task_id
#             ref_code_path: str = ""
#             offline_feedback: str = ""
        
#         args = Args()
#         task_logger = get_task_logger(task_id)
#         idea_generator = IdeaGenerator(args, task_logger)
#         idea_generators[task_id] = idea_generator  # 保存实例供后续使用
        
#         # 执行想法生成
#         task_status[task_id]['current_progress'] = 'Generating ideas...'
#         logger.info(f"Starting idea generation for task: {task_id}")
        
#         result = await idea_generator.generate_ideas()
        
#         # 检查是否需要反馈
#         if isinstance(result, dict) and result.get('status') == 'awaiting_feedback':
#             logger.info(f"Task {task_id} is awaiting user feedback")
#             task_status[task_id] = {
#                 'status': 'awaiting_feedback',
#                 'current_progress': 'Waiting for user feedback'
#             }
            
#             task_results[task_id] = {
#                 'status': 'awaiting_feedback',
#                 'current_ideas': result['ideas']
#             }
#             return
             
#     except Exception as e:
#         logger.info(f"Task {task_id} failed: {str(e)}")
#         import traceback
#         error_trace = traceback.format_exc()
        
#         task_status[task_id] = {
#             'status': 'failed',
#             'current_progress': 'Failed',
#             'end_time': datetime.now().isoformat(),
#             'error': str(e),
#             'traceback': error_trace
#         }
        
#         task_results[task_id] = {
#             'success': False,
#             'error': str(e),
#             'traceback': error_trace
#         }


#为了找出错误的版本

async def run_idea_generation_task(request: IdeaGenerationRequest):
    """后台执行想法生成"""
    try:
        task_id = request.task_config.task_id
        task_status[task_id] = {
            'status': 'running',
            'current_progress': 'Setting up task...',
            'start_time': datetime.now().isoformat()
        }
        
        # 设置任务目录
        output_dir = setup_task_directory(request.task_config)
        
        # 创建 IdeaGenerator 实例
        @dataclass
        class Args:
            config: str = request.task_config.config_path
            task_dir: str = output_dir
            task_name: str = task_id
            ref_code_path: str = ""
            offline_feedback: str = ""
        
        args = Args()
        task_logger = get_task_logger(task_id)
        idea_generator = IdeaGenerator(args, task_logger)
        idea_generators[task_id] = idea_generator  # 保存实例供后续使用
        
        # 执行想法生成
        task_status[task_id]['current_progress'] = 'Generating ideas...'
        logger.info(f"Starting idea generation for task: {task_id}")
        
        result = await idea_generator.generate_ideas()
        
        # 检查是否需要反馈
        if isinstance(result, dict) and result.get('status') == 'awaiting_feedback':
            logger.info(f"Task {task_id} is awaiting user feedback")
            task_status[task_id] = {
                'status': 'awaiting_feedback',
                'current_progress': 'Waiting for user feedback'
            }
            
            task_results[task_id] = {
                'status': 'awaiting_feedback',
                'current_ideas': result['ideas']
            }
            return
         
        # 如果 generate_ideas 最终返回的是最终结果，你也可以在这里保存 result
        task_status[task_id]['status'] = 'completed'
        task_status[task_id]['current_progress'] = 'Completed'

    except Exception as e:
        # ⭐ 关键：打印完整 traceback 到日志
        logger.exception(f"Task {task_id} failed")

        error_trace = traceback.format_exc()
        
        task_status[task_id] = {
            'status': 'failed',
            'current_progress': 'Failed',
            'end_time': datetime.now().isoformat(),
            'error': str(e),
            'traceback': error_trace
        }
        
        task_results[task_id] = {
            'success': False,
            'error': str(e),
            'traceback': error_trace
        }

async def process_user_feedback(task_id: str, feedback: Dict[str, Any]):
    """后台处理用户反馈并继续执行"""
    try:
        if task_id not in idea_generators:
            raise ValueError(f"Idea generator not found for task {task_id}")
        
        idea_generator = idea_generators[task_id]
        output_dir = task_results[task_id].get('output_dir')
        
        task_status[task_id]['status'] = 'running'
        task_status[task_id]['current_progress'] = 'Processing feedback and continuing...'
        task_status[task_id]['resumed_time'] = datetime.now().isoformat()
        
        logger.info(f"Processing feedback for task: {task_id}")
        
        # add_feedback 内部会自动调用 resume_session (因为 auto_resume=True)
        await idea_generator.add_user_feedback(feedback)
        
        # 继续轮询直到完成或再次需要反馈
        while True:
            result = await idea_generator.check_session_status()
            
            if isinstance(result, dict) and result.get('status') == 'awaiting_feedback':
                logger.info(f"Task {task_id} is awaiting user feedback again")
                task_status[task_id] = {
                    'status': 'awaiting_feedback',
                    'current_progress': 'Waiting for user feedback',
                    'session_id': result['session_id'],
                    'iterations': result['iterations'],
                    'paused_time': datetime.now().isoformat()
                }
                
                task_results[task_id] = {
                    'status': 'awaiting_feedback',
                    'session_id': result['session_id'],
                    'current_ideas': result['ideas'],
                    'iterations': result['iterations'],
                    'output_dir': output_dir
                }
                return
            
            elif result == 'completed':
                # 会话完成
                result = await idea_generator.get_final_results()
                                
                # 完成
                task_status[task_id] = {
                    'status': 'completed',
                    'current_progress': 'Completed',
                    'end_time': datetime.now().isoformat()
                }
                
                task_results[task_id] = {
                    'success': True,
                    "current_ideas": result,
                    "output_dir": output_dir
                }
                
                logger.info(f"Task {task_id} completed successfully after feedback")
                return
            
            # 继续等待
            await asyncio.sleep(1)
        
    except Exception as e:
        logger.error(f"Task {task_id} feedback processing failed: {str(e)}")
        import traceback
        error_trace = traceback.format_exc()
        
        task_status[task_id] = {
            'status': 'failed',
            'current_progress': 'Failed during feedback processing',
            'end_time': datetime.now().isoformat(),
            'error': str(e),
            'traceback': error_trace
        }
        
        task_results[task_id] = {
            'success': False,
            'error': str(e),
            'traceback': error_trace
        }


# ============================================================================
# API 端点
# ============================================================================
@app.get("/")
async def root():
    """API根端点"""
    return {
        "message": "InternAgent API Server",
        "version": "1.0.0",
        "endpoints": {
            "health": "/health",
            "generate_ideas": "/api/v1/ideas/generate",
            "run_experiments": "/api/v1/experiments/run",
            "full_pipeline": "/api/v1/pipeline/run",
            "task_status": "/api/v1/tasks/{task_id}",
            "task_result": "/api/v1/tasks/{task_id}/result"
        }
    }


@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "active_tasks": len([t for t in task_status.values() if t['status'] == 'running'])
    }


@app.post("/api/v1/ideas/generate")
async def generate_ideas(
    request: IdeaGenerationRequest,
    background_tasks: BackgroundTasks
):
    """
    生成研究想法
    返回任务ID,可通过 /api/v1/tasks/{task_id} 查询状态
    """
    # 初始化任务状态
    task_status[request.task_config.task_id] = {
        'status': 'pending',
        'current_progress': 'Task queued',
        'created_time': datetime.now().isoformat()
    }
    
    # 添加后台任务
    #用于在 API 请求响应后异步执行耗时操作，不阻塞主线程。
    background_tasks.add_task(run_idea_generation_task, request)
    
    return {
        "task_id": request.task_config.task_id,
        "message": "Idea generation task started",
        "status_url": f"/api/v1/tasks/{request.task_config.task_id}"
    }


@app.post("/api/v1/tasks/{task_id}/feedback")
async def add_feedback(task_id: str, feedback_request: FeedbackRequest, background_tasks: BackgroundTasks):
    """添加用户反馈并自动继续会话"""
    if task_id not in task_status:
        raise HTTPException(status_code=404, detail="Task not found")
    
    if task_status[task_id]['status'] != 'awaiting_feedback':
        raise HTTPException(
            status_code=400,
            detail=f"Task is not awaiting feedback. Current status: {task_status[task_id]['status']}"
        )
    
    if task_id not in idea_generators:
        raise HTTPException(status_code=500, detail="Idea generator not found")
    
    # 添加后台任务处理反馈
    background_tasks.add_task(process_user_feedback, task_id, feedback_request.feedback)
    
    return {
        "task_id": task_id,
        "message": "Feedback submitted, processing in background",
        "status_url": f"/api/v1/tasks/{task_id}"
    }


@app.get("/api/v1/tasks/{task_id}")
async def get_task_status(task_id: str):
    """查询任务状态"""
    if task_id not in task_status:
        raise HTTPException(status_code=404, detail="Task not found")
    
    status = task_status[task_id]
    
    # 先展开 status,再设置 task_id,避免覆盖
    response = {
        "task_id": task_id,
        "status": status['status'],
        "current_progress": status.get('current_progress', ''),
    }

    # 将 current_progress 字段替换为日志中的最新执行日志
    # 使用正则表达式过滤,只提取 Agent 活动的关键信息
    try:
        import re
        log_path = Path(os.getcwd()) / "InternAgent" / "logs" / "tasks" / f"{task_id}.log"
        latest_log_line = None

        # 正则模式:匹配包含 "Agent:" 的日志行
        agent_pattern = re.compile(r'([\w\s]+Agent: [^\n]+)')

        if log_path.exists():
            with open(log_path, 'r', encoding='utf-8', errors='ignore') as lf:
                lines = lf.readlines()
                for line in reversed(lines):
                    matches = re.findall(agent_pattern, line.strip())
                    if matches:
                        # 提取完整的 Agent 消息部分 (不再移除最后一个词)
                        latest_log_line = matches[0].strip()
                        break

        if latest_log_line:
            response['current_progress'] = latest_log_line
        # 如果没找到日志,保留原始 current_progress
        elif not response.get('current_progress'):
            response['current_progress'] = "No recent agent activity"

        logger.debug(f"Task {task_id} progress from log: {response['current_progress'][:100] if response.get('current_progress') else 'None'}")
    except Exception as e:
        logger.warning(f"Failed to read task log for {task_id}: {e}")
        # 保留原始 current_progress,不覆盖为错误信息

    # 如果任务等待反馈,包含当前想法
    if status.get('status') == 'awaiting_feedback' and task_id in task_results:
        result = task_results[task_id]
        response['current_ideas'] = result.get('current_ideas', "")
    
    # 如果任务完成,包含结果预览
    elif status.get('status') == 'completed' and task_id in task_results:
        result = task_results[task_id]
        response['current_ideas'] = result.get('current_ideas', "")
    
    return response


@app.get("/api/v1/tasks/{task_id}/result")
async def get_task_result(task_id: str):
    """获取任务完整结果"""
    if task_id not in task_status:
        raise HTTPException(status_code=404, detail="Task not found")
    
    if task_status[task_id]['status'] != 'completed':
        raise HTTPException(
            status_code=400,
            detail=f"Task is not completed yet. Current status: {task_status[task_id]['status']}"
        )
    
    if task_id not in task_results:
        raise HTTPException(status_code=404, detail="Task result not found")
    
    return {
        "task_id": task_id,
        "status": task_status[task_id],
        "result": task_results[task_id]
    }


@app.get("/api/v1/tasks")
async def list_tasks(status_filter: Optional[str] = None):
    """列出所有任务"""
    tasks = []
    for task_id, status in task_status.items():
        if status_filter is None or status['status'] == status_filter:
            tasks.append({
                "task_id": task_id,
                **status
            })
    
    return {
        "total": len(tasks),
        "tasks": tasks
    }


@app.delete("/api/v1/tasks/{task_id}")
async def delete_task(task_id: str):
    """删除任务记录"""
    if task_id not in task_status:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # 只允许删除已完成或失败的任务
    if task_status[task_id]['status'] == 'running':
        raise HTTPException(
            status_code=400,
            detail="Cannot delete running task"
        )
    
    del task_status[task_id]
    if task_id in task_results:
        del task_results[task_id]
    
    return {"message": "Task deleted successfully"}


# ============================================================================
# 启动服务器
# ============================================================================
if __name__ == "__main__":
    args = parse_arguments() 
    # Setup task directory

    uvicorn.run(
        "api_server:app",
        host=args.host,
        port=args.port,
        reload=args.reload
    )
